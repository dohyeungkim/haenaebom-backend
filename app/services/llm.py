"""Ollama 호출 공통부.

- Ollama 고유 API(/api/chat)를 쓰고 `format`에 JSON 스키마를 넘겨 출력 형식을 강제한다(제약 디코딩).
- Cloud Run에 비공개로 올린 Ollama는 서비스 계정 ID 토큰으로 호출한다.
"""

import asyncio
import json
import logging
import time

import httpx

from app.config import Settings

log = logging.getLogger(__name__)

PROVIDER = "ollama"
_METADATA_TOKEN_URL = (
    "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/identity"
)
_token_cache: dict[str, tuple[str, float]] = {}


def enabled(settings: Settings) -> bool:
    return bool(settings.ollama_base_url)


async def _auth_headers(client: httpx.AsyncClient, settings: Settings) -> dict:
    if settings.ollama_auth != "google":
        return {}
    audience = settings.ollama_base_url.rstrip("/")
    cached = _token_cache.get(audience)
    if cached and cached[1] > time.time():
        return {"Authorization": f"Bearer {cached[0]}"}
    r = await client.get(
        _METADATA_TOKEN_URL, params={"audience": audience}, headers={"Metadata-Flavor": "Google"}
    )
    r.raise_for_status()
    _token_cache[audience] = (r.text, time.time() + 50 * 60)  # 토큰 수명 1시간
    return {"Authorization": f"Bearer {r.text}"}


async def _ask_llm(
    client: httpx.AsyncClient, settings: Settings, system: str, user: str, schema: dict | None
) -> dict:
    resp = await client.post(
        f"{settings.ollama_base_url.rstrip('/')}/api/chat",
        headers=await _auth_headers(client, settings),
        json={
            "model": settings.ollama_model,
            "stream": False,
            "think": False,
            "format": schema or "json",
            "keep_alive": -1,
            "options": {"temperature": 0.2, "num_predict": 320},  # 두세 문장이면 충분, 폭주 방지
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        },
    )
    resp.raise_for_status()
    content = resp.json()["message"]["content"]
    start, end = content.find("{"), content.rfind("}")
    data = json.loads(content[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("LLM 응답이 JSON 객체가 아님")
    return data


async def chat_json(
    settings: Settings, system: str, payload: dict, schema: dict | None = None, timeout: float | None = None
) -> tuple[dict, str] | None:
    """성공하면 (JSON, "ollama"), 설정이 없거나 실패하면 None (호출한 쪽이 규칙으로 대체).
    timeout: 이 호출만의 제한 시간(초). 없으면 LLM_TIMEOUT_SECONDS."""
    if not enabled(settings):
        return None
    user = json.dumps(payload, ensure_ascii=False)
    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=timeout or settings.llm_timeout_seconds) as client:
            data = await asyncio.wait_for(_ask_llm(client, settings, system, user, schema),
                                          timeout or settings.llm_timeout_seconds)
        log.info("ollama ok model=%s %.0fms", settings.ollama_model, (time.perf_counter() - started) * 1000)
        return data, PROVIDER
    except Exception as e:  # 네트워크/시간 초과/형식 오류 → 규칙 기반으로
        log.warning("ollama failed after %.0fms: %r", (time.perf_counter() - started) * 1000, e)
        return None


async def warmup(settings: Settings) -> dict:
    """GPU 인스턴스를 깨우고 모델을 메모리에 올린다."""
    if not enabled(settings):
        return {"llm": "none", "ready": False}
    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=settings.llm_warmup_timeout_seconds) as client:
            r = await client.post(
                f"{settings.ollama_base_url.rstrip('/')}/api/generate",
                headers=await _auth_headers(client, settings),
                json={"model": settings.ollama_model, "keep_alive": -1},
            )
            r.raise_for_status()
        return {"llm": PROVIDER, "ready": True, "ms": round((time.perf_counter() - started) * 1000)}
    except Exception as e:
        log.warning("ollama warmup failed: %r", e)
        return {"llm": PROVIDER, "ready": False}

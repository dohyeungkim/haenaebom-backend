"""사람 목소리에 가까운 음성 안내 (Google Cloud Text-to-Speech, Chirp 3 HD).

- 같은 문장은 한 번만 합성한다: 서버 메모리 캐시 + 응답에 오래 가는 Cache-Control (브라우저도 저장).
- 합성 전에 읽기 좋게 다듬는다: '−' → 빼기, 2잔 → 두 잔, 따옴표 빼기 등.
- 공개 주소라서 글자 수와 (캐시에 없는) 합성 횟수를 제한한다. 실패하면 키오스크가 브라우저 음성으로 대신 읽는다.
"""

import asyncio
import logging
import re
import time
from collections import OrderedDict

import httpx

from app.config import Settings

log = logging.getLogger(__name__)

MAX_CHARS = 300
_API = "https://texttospeech.googleapis.com/v1/text:synthesize"
_METADATA_TOKEN_URL = "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"

_cache: "OrderedDict[tuple[str, str, str], bytes]" = OrderedDict()
_CACHE_SIZE = 1500  # 문장 하나 약 20~60KB
_inflight: dict[tuple[str, str, str], asyncio.Future] = {}
_token: tuple[str, float] | None = None
_recent: list[float] = []  # 최근 1분 동안 실제로 합성한 시각


class TtsUnavailable(Exception):
    pass


class TtsBusy(Exception):
    pass


# ---------------------------------------------------------------- 읽기 좋게 다듬기

_NATIVE = ["", "한", "두", "세", "네", "다섯", "여섯", "일곱", "여덟", "아홉", "열",
           "열한", "열두", "열세", "열네", "열다섯", "열여섯", "열일곱", "열여덟", "열아홉", "스무"]
_KO_COUNT = re.compile(r"(?<![\d,.])(\d{1,2})\s?(잔|개|번|자리|가지|명)(?![가-힣]*호)")
_QUOTED = {
    "ko": re.compile(r"['‘’]([^'‘’\n]{1,40}?)['’]"),  # 닫는 따옴표 뒤에 조사가 붙는다 ('결제하기'를)
    "en": re.compile(r"(?<![\w’'])['‘’]([^'‘’\n]{1,40}?)['’](?![\w])"),  # isn't 같은 어포스트로피는 그대로
}


def normalize(text: str, lang: str) -> str:
    """화면 글자를 사람이 읽듯 바꾼다. (화면 자막은 그대로, 소리만 바뀐다)"""
    t = " ".join(text.split())
    if lang == "ko":
        t = t.replace("'−'", "'빼기'").replace("'-'", "'빼기'").replace("'+'", "'더하기'")
        t = t.replace("−", "빼기 ").replace("·", ", ")

        def native(m: re.Match) -> str:
            n = int(m.group(1))
            return f"{_NATIVE[n]} {m.group(2)}" if 1 <= n <= 20 else m.group(0)

        t = _KO_COUNT.sub(native, t)
        t = re.sub(r"(\d{1,3}(?:,\d{3})+|\d+)원", lambda m: f"{m.group(1).replace(',', '')}원", t)
    else:
        t = t.replace("'−'", "'minus'").replace("'-'", "'minus'").replace("'+'", "'plus'")
        t = t.replace("−", "minus ").replace("₩", "").replace("·", ", ").replace("/", " or ")
    t = _QUOTED["ko" if lang == "ko" else "en"].sub(r"\1", t)  # 따옴표는 소리 내지 않는다 (자막에서만 버튼 이름 표시)
    return re.sub(r"\s+", " ", t).strip()


# ---------------------------------------------------------------- 합성


async def _access_token(client: httpx.AsyncClient, settings: Settings) -> str:
    global _token
    if settings.tts_access_token:  # 로컬 개발용 (gcloud auth print-access-token)
        return settings.tts_access_token
    if _token and _token[1] > time.time():
        return _token[0]
    r = await client.get(_METADATA_TOKEN_URL, headers={"Metadata-Flavor": "Google"}, timeout=3)
    r.raise_for_status()
    data = r.json()
    _token = (data["access_token"], time.time() + int(data.get("expires_in", 3600)) - 120)
    return _token[0]


async def _synthesize(settings: Settings, text: str, lang: str, voice: str) -> bytes:
    async with httpx.AsyncClient(timeout=settings.tts_timeout_seconds) as client:
        token = await _access_token(client, settings)
        headers = {"Authorization": f"Bearer {token}"}
        if settings.tts_quota_project:
            headers["x-goog-user-project"] = settings.tts_quota_project
        r = await client.post(_API, headers=headers, json={
            "input": {"text": text},
            "voice": {"languageCode": "ko-KR" if lang == "ko" else "en-US", "name": voice},
            "audioConfig": {"audioEncoding": "MP3", "speakingRate": settings.tts_speaking_rate,
                            "sampleRateHertz": 24000},
        })
        r.raise_for_status()
        import base64
        return base64.b64decode(r.json()["audioContent"])


def _allow_new_synthesis(settings: Settings) -> bool:
    now = time.time()
    while _recent and _recent[0] < now - 60:
        _recent.pop(0)
    if len(_recent) >= settings.tts_max_per_minute:
        return False
    _recent.append(now)
    return True


async def speak(settings: Settings, text: str, lang: str) -> bytes:
    """mp3 바이트. 캐시에 있으면 바로, 없으면 합성한다."""
    if not settings.tts_enabled:
        raise TtsUnavailable("음성 합성을 쓰지 않도록 설정됨")
    voice = settings.tts_voice_ko if lang == "ko" else settings.tts_voice_en
    spoken = normalize(text, lang)
    key = (lang, voice, spoken)
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]
    if key in _inflight:  # 미리 받기와 재생이 같은 문장을 동시에 부를 때 한 번만 합성
        return await asyncio.shield(_inflight[key])
    if not _allow_new_synthesis(settings):
        raise TtsBusy("잠시 요청이 많아요")
    fut: asyncio.Future = asyncio.get_running_loop().create_future()
    _inflight[key] = fut
    try:
        t0 = time.monotonic()
        audio = await _synthesize(settings, spoken, lang, voice)
        log.info("tts %s %d chars %.0fms", lang, len(spoken), (time.monotonic() - t0) * 1000)
        _cache[key] = audio
        while len(_cache) > _CACHE_SIZE:
            _cache.popitem(last=False)
        fut.set_result(audio)
        return audio
    except Exception as e:  # noqa: BLE001
        log.warning("tts failed: %r", e)
        err = TtsUnavailable(str(e))
        fut.set_exception(err)
        fut.exception()  # 기다리는 쪽이 없어도 경고가 남지 않게
        raise err from e
    finally:
        _inflight.pop(key, None)

"""음성 안내: 문장 → mp3. 키오스크가 자막을 읽어 줄 때 부른다. 실패하면 키오스크가 브라우저 음성을 쓴다."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.config import Settings, get_settings
from app.services import tts
from app.services.i18n import Lang

router = APIRouter(tags=["speech"])


@router.get("/tts", responses={200: {"content": {"audio/mpeg": {}}}})
async def speak(
    text: str = Query(min_length=1, max_length=tts.MAX_CHARS),
    lang: Lang = Query("ko"),
    settings: Settings = Depends(get_settings),
) -> Response:
    """같은 문장은 서버·브라우저 캐시에서 바로 나온다."""
    try:
        audio = await tts.speak(settings, text, lang)
    except tts.TtsBusy:
        raise HTTPException(429, "잠시 요청이 많아요") from None
    except tts.TtsUnavailable:
        raise HTTPException(503, "음성을 만들지 못했어요") from None
    return Response(audio, media_type="audio/mpeg",
                    headers={"Cache-Control": "public, max-age=2592000, immutable"})

"""연습에 쓰는 고정 데이터: 메뉴, 미션, 전체 시범."""

from fastapi import APIRouter, Depends, HTTPException

from app.config import Settings, get_settings
from app.schemas import Demo
from app.services import llm
from app.services import missions as svc
from app.services.menu import Menu, get_menu

router = APIRouter(tags=["catalog"])


def get_mission(mission_id: str) -> svc.Mission:
    m = svc.load_missions().get(mission_id)
    if m is None:
        raise HTTPException(404, "미션이 없습니다")
    return m


@router.get("/menu")
def menu(m: Menu = Depends(get_menu)) -> dict:
    return m.public()


@router.get("/missions")
def list_missions(menu: Menu = Depends(get_menu)) -> dict:
    return {"missions": [svc.mission_public(menu, m) for m in svc.load_missions().values()]}


@router.get("/missions/{mission_id}")
def mission(mission_id: str, menu: Menu = Depends(get_menu)) -> dict:
    return svc.mission_public(menu, get_mission(mission_id))


@router.get("/missions/{mission_id}/demo", response_model=Demo)
def mission_demo(mission_id: str, menu: Menu = Depends(get_menu)) -> dict:
    """[시범 먼저 보기]: 처음부터 끝까지 정답 순서."""
    return svc.demo_script(menu, get_mission(mission_id))


@router.post("/ai/warmup", status_code=202)
async def warmup(settings: Settings = Depends(get_settings)) -> dict:
    """연습을 시작할 때 한 번 부른다(응답을 기다리지 않음). 잠든 GPU 서버를 깨우고 모델을 올린다."""
    return await llm.warmup(settings)

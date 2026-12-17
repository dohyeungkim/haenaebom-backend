"""연습 진행: 시작 → 조작 기록(실시간 시범) → 힌트 → 채점 → 다시 도전."""

import hashlib
import secrets
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.models import Practice, PracticeAttempt, PracticeEvent
from app.routers.catalog import get_mission
from app.schemas import (
    Cart, EventResult, HintIn, HintOut, PracticeOut, PracticeStart, SubmitIn, SubmitOut, Summary, TapEvent,
)
from app.services import coach
from app.services import missions as svc
from app.services.menu import Menu, get_menu

router = APIRouter(prefix="/practices", tags=["practices"])


def _practice(db: Session, practice_id: uuid.UUID) -> Practice:
    p = db.get(Practice, practice_id)
    if p is None:
        raise HTTPException(404, "연습이 없습니다")
    return p


def _lines(menu: Menu, cart: Cart) -> list[svc.CartLine]:
    unknown = sorted({i.menu_id for i in cart.items} - menu.items.keys())
    if unknown:
        raise HTTPException(422, f"메뉴에 없는 menu_id: {unknown}")
    return svc.to_cart_lines(menu, cart.items)


def _hash(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()


def _summary(p: Practice) -> dict:
    end = p.finished_at or datetime.now(timezone.utc)
    start = p.started_at if p.started_at.tzinfo else p.started_at.replace(tzinfo=timezone.utc)
    end = end if end.tzinfo else end.replace(tzinfo=timezone.utc)
    return {
        "practice_id": p.id, "mission_id": p.mission_id, "passed": p.passed, "attempts": p.attempts,
        "hints_used": p.hints_used, "interventions": p.interventions,
        "elapsed_seconds": round((end - start).total_seconds(), 1),
        "practice_order_number": p.practice_order_number,
    }


@router.post("", status_code=status.HTTP_201_CREATED, response_model=PracticeOut)
def start(body: PracticeStart, db: Session = Depends(get_db), menu: Menu = Depends(get_menu)) -> dict:
    m = get_mission(body.mission_id)
    p = Practice(mission_id=m.id, assist=body.assist)
    db.add(p)
    db.commit()
    return {"practice_id": p.id, "assist": p.assist, "mission": svc.mission_public(menu, m)}


@router.get("/{practice_id}", response_model=Summary)
def summary(practice_id: uuid.UUID, db: Session = Depends(get_db)) -> dict:
    return _summary(_practice(db, practice_id))


@router.post("/{practice_id}/events", response_model=EventResult)
async def tap(
    practice_id: uuid.UUID, body: TapEvent,
    db: Session = Depends(get_db), menu: Menu = Depends(get_menu), settings: Settings = Depends(get_settings),
) -> dict:
    """버튼을 누를 때마다 보낸다. 바로잡아야 할 실수면 시범 하나를 돌려준다 (요구사항 F-01)."""
    p = _practice(db, practice_id)
    m = get_mission(p.mission_id)
    lines = _lines(menu, body.cart)
    cart_json = body.cart.model_dump()
    db.add(PracticeEvent(practice_id=p.id, kind="tap", target=body.target, screen=body.screen, cart=cart_json,
                         detail=body.context.model_dump() if body.context else None))

    intervention = None
    if p.assist and not p.passed:
        intervention = await coach.intervene(menu, m, lines, body.cart.dine_option, body.target, settings)
        if intervention:
            key = _hash(coach.situation_key("", lines, body.cart.dine_option, {})
                        + intervention["mistake"]["type"] + str(intervention["mistake"]["menu_id"]))
            last = db.scalars(select(PracticeEvent).where(
                PracticeEvent.practice_id == p.id, PracticeEvent.kind == "intervention"
            ).order_by(PracticeEvent.id.desc()).limit(1)).first()
            if last is not None and last.situation == key:
                intervention = None  # 같은 실수를 고치지 않고 계속 누르면 같은 시범을 되풀이하지 않는다
            else:
                p.interventions += 1
                db.add(PracticeEvent(practice_id=p.id, kind="intervention", target=body.target,
                                     screen=body.screen, cart=cart_json, situation=key,
                                     detail={k: intervention[k] for k in ("mistake", "action_id", "source")}))
    db.commit()
    return {"intervention": intervention}


@router.post("/{practice_id}/hints", response_model=HintOut)
async def hint(
    practice_id: uuid.UUID, body: HintIn,
    db: Session = Depends(get_db), menu: Menu = Depends(get_menu), settings: Settings = Depends(get_settings),
) -> dict:
    """[힌트] 버튼. 같은 상황에서 다시 누르면 더 구체적으로 (1 → 2 → 3) (요구사항 F-03)."""
    p = _practice(db, practice_id)
    m = get_mission(p.mission_id)
    lines = _lines(menu, body.cart)
    ctx = {**(body.context.model_dump() if body.context else {}), "screen": body.screen}
    key = _hash(coach.situation_key(body.screen, lines, body.cart.dine_option, ctx))
    level = 1
    if not body.question:
        before = db.scalar(select(func.count()).where(
            PracticeEvent.practice_id == p.id, PracticeEvent.kind == "hint", PracticeEvent.situation == key)) or 0
        level = min(before + 1, 3)
    result = await coach.hint(menu, m, lines, body.cart.dine_option, ctx, level, body.question, settings)
    p.hints_used += 1
    db.add(PracticeEvent(practice_id=p.id, kind=result["kind"], screen=body.screen,
                         cart=body.cart.model_dump(), situation=key,
                         detail={"level": result["level"], "question": body.question, "text": result["text"],
                                 "source": result["source"]}))
    db.commit()
    return result


@router.post("/{practice_id}/submit", response_model=SubmitOut)
def submit(
    practice_id: uuid.UUID, body: SubmitIn, db: Session = Depends(get_db), menu: Menu = Depends(get_menu),
) -> dict:
    """주문을 마칠 때 (결제 단계 끝). 실제 주문·결제는 없다. 채점하고, 틀리면 처음부터 끝까지 시범을 돌려준다."""
    p = _practice(db, practice_id)
    m = get_mission(p.mission_id)
    lines = _lines(menu, body.cart)
    mistakes = svc.grade(menu, m, lines, body.cart.dine_option, body.points_saved, body.payment_method)
    passed = not mistakes
    p.attempts += 1
    if passed and not p.passed:
        p.passed = True
        p.finished_at = datetime.now(timezone.utc)
        p.practice_order_number = str(100 + secrets.randbelow(900))
    db.add(PracticeAttempt(practice_id=p.id, attempt_no=p.attempts, passed=passed,
                           items=[i.model_dump() for i in body.cart.items], dine_option=body.cart.dine_option,
                           mistakes=mistakes, elapsed_seconds=body.elapsed_seconds))
    db.add(PracticeEvent(practice_id=p.id, kind="submit", target="confirm:submit", screen="confirm",
                         cart=body.cart.model_dump(),  # 적립·결제 선택은 열을 늘리지 않고 여기에 남긴다
                         detail={"passed": passed, "points_saved": body.points_saved,
                                 "payment_method": body.payment_method}))
    db.commit()

    message = menu.t.submit_message(passed, first_try=p.attempts == 1, empty=not lines)
    return {
        "passed": passed,
        "attempt_no": p.attempts,
        "message": message,
        "mistakes": mistakes,
        "demo": None if passed else svc.demo_script(menu, m, mistakes),
        "practice_order_number": p.practice_order_number if passed else None,
        "next_mission_id": svc.next_mission_id(m.id) if passed else None,
        "summary": _summary(p),
    }

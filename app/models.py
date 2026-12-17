"""교육용 연습 기록. 학습자 계정·장기 이력은 두지 않는다 (요구사항 6.2 개발 제외 범위)."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Practice(Base):
    """미션 하나를 연습하는 한 번. 다시 도전해도 같은 연습이다."""

    __tablename__ = "practices"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    mission_id: Mapped[str] = mapped_column(String(32), index=True)
    assist: Mapped[bool] = mapped_column(Boolean, default=True)  # 실시간 시범을 켤지
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    passed: Mapped[bool] = mapped_column(Boolean, default=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    hints_used: Mapped[int] = mapped_column(Integer, default=0)
    interventions: Mapped[int] = mapped_column(Integer, default=0)
    practice_order_number: Mapped[str | None] = mapped_column(String(8))


class PracticeEvent(Base):
    """조작 기록 (요구사항 협의 3: 누른 버튼, 화면, 장바구니, 시각)과 코칭 기록."""

    __tablename__ = "practice_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    practice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("practices.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # tap / intervention / hint / answer / submit
    target: Mapped[str | None] = mapped_column(String(120))
    screen: Mapped[str | None] = mapped_column(String(16))
    cart: Mapped[dict | None] = mapped_column(JSON)
    situation: Mapped[str | None] = mapped_column(String(40), index=True)  # 같은 상황 판별용 해시
    detail: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PracticeAttempt(Base):
    """주문을 마쳐 채점한 기록."""

    __tablename__ = "practice_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    practice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("practices.id", ondelete="CASCADE"), index=True)
    attempt_no: Mapped[int] = mapped_column(Integer)
    passed: Mapped[bool] = mapped_column(Boolean)
    items: Mapped[list] = mapped_column(JSON)
    dine_option: Mapped[str | None] = mapped_column(String(16))
    mistakes: Mapped[list] = mapped_column(JSON)
    elapsed_seconds: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

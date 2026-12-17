import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StrictInt, StrictStr

DineOption = Literal["dine_in", "takeout"]
PaymentMethod = Literal["card", "qr"]
Screen = Literal["menu", "option", "cart", "confirm"]  # 서버에 힌트를 묻는 화면
# 앱의 전체 흐름: 매장/포장(dine) → 메뉴 → 주문 확인 → 적립(points) → 결제(pay)
FlowScreen = Literal["dine", "menu", "option", "cart", "confirm", "points", "pay"]
Source = Literal["ollama", "rule"]


# ---------- 장바구니 (키오스크가 들고 있는 상태를 그대로 보낸다) ----------


class CartLine(BaseModel):
    menu_id: Annotated[StrictStr, Field(min_length=1, max_length=64)]
    quantity: Annotated[StrictInt, Field(gt=0, le=20)]
    options: dict[str, str] = Field(default_factory=dict, examples=[{"temp": "ice"}])


class Cart(BaseModel):
    items: list[CartLine] = Field(default_factory=list, max_length=30)
    dine_option: DineOption | None = None


class Context(BaseModel):
    """화면에서 지금 열려 있는 것. 힌트를 더 정확하게 만든다 (모두 선택)."""

    category: str | None = Field(default=None, description="지금 보고 있는 카테고리 탭")
    open_menu_id: str | None = Field(default=None, description="상세(옵션) 시트가 열린 메뉴")
    sheet_options: dict[str, str] | None = Field(default=None, description="시트에서 지금 고른 옵션")
    sheet_quantity: int | None = Field(default=None, ge=1, le=20, description="시트의 수량")


# ---------- 시범 ----------


class DemoStep(BaseModel):
    screen: FlowScreen
    action: Literal["tap"]
    target: str = Field(description="화면 요소의 data-demo 이름", examples=["cart:minus:americano.temp-ice"])
    say: str = Field(description="자막·음성으로 안내할 문장")


class Demo(BaseModel):
    focus_step: int | None = Field(description="천천히·강조할 단계 (학습자가 틀린 곳, 또는 직접 누를 버튼)")
    steps: list[DemoStep]


# ---------- 연습 ----------


class PracticeStart(BaseModel):
    mission_id: str
    assist: bool = Field(default=True, description="true: 실수하면 바로 시범(도움 받으며 연습) / false: 끝까지 혼자")


class PracticeOut(BaseModel):
    practice_id: uuid.UUID
    assist: bool
    mission: dict


class TapEvent(BaseModel):
    type: Literal["tap"] = "tap"
    target: str = Field(max_length=120, description="누른 요소의 data-demo 이름", examples=["add-to-cart"])
    screen: FlowScreen = Field(description="누른 뒤의 화면")
    cart: Cart = Field(description="누른 뒤의 장바구니")
    context: Context | None = None


class InterventionMistake(BaseModel):
    type: Literal["extra_item", "wrong_option", "over_quantity", "under_quantity", "missing_item"]
    menu_id: str | None
    message: str


class Intervention(BaseModel):
    mistake: InterventionMistake
    action_id: str = Field(description="AI가 고른 시범 동작 (미리 정의된 후보 중 하나)")
    say: str = Field(description="시범 전에 보여 주고 읽어 줄 말")
    demo: Demo
    after_demo: str = Field(description="시범 뒤, 상태를 되돌린 다음 보여 줄 말")
    expected_target: str = Field(description="학습자가 직접 눌러야 할 버튼 (강조 표시)")
    restore: bool = Field(description="항상 true: 시범 직전 상태로 되돌린다")
    source: Source
    ai_ok: bool = Field(description="false면 AI가 답하지 못해 기본 시범을 고른 것")


class EventResult(BaseModel):
    intervention: Intervention | None


class HintIn(BaseModel):
    screen: Screen
    cart: Cart
    context: Context | None = None
    question: str | None = Field(default=None, max_length=200,
                                 description="말로/글로 물어본 질문. 있으면 힌트 단계 대신 답을 준다")


class HintOut(BaseModel):
    kind: Literal["hint", "answer"]
    level: int | None = Field(description="같은 상황에서 몇 번째 힌트인지 (1 생각할 거리 / 2 버튼 짚기 / 3 시범)")
    text: str = Field(description="큰 글씨로 보여 주고 읽어 줄 문장")
    highlight_target: str | None = Field(description="강조할 버튼 (2단계·답변)")
    demo: Demo | None = Field(description="3단계일 때만")
    source: Source
    ai_ok: bool


class SubmitIn(BaseModel):
    cart: Cart
    elapsed_seconds: float | None = Field(default=None, ge=0)
    points_saved: bool | None = Field(default=None, description="적립 화면에서 적립했으면 true, 건너뛰었으면 false")
    payment_method: PaymentMethod | None = Field(default=None, description="결제 화면에서 고른 결제 방법")


class Mistake(BaseModel):
    type: Literal["wrong_menu", "missing_item", "extra_item", "wrong_quantity", "wrong_option",
                  "wrong_dine_option", "wrong_points", "wrong_payment"]
    menu_id: str | None
    expected: str | None
    actual: str | None
    message: str


class Summary(BaseModel):
    practice_id: uuid.UUID
    mission_id: str
    passed: bool
    attempts: int
    hints_used: int
    interventions: int
    elapsed_seconds: float | None
    practice_order_number: str | None


class SubmitOut(BaseModel):
    passed: bool
    attempt_no: int
    message: str
    mistakes: list[Mistake]
    demo: Demo | None = Field(description="실패했을 때만. 처음부터 끝까지 정답 순서")
    practice_order_number: str | None = Field(description="성공 시 화면(또는 Unity 카페)에 보여 줄 연습용 주문번호")
    next_mission_id: str | None
    summary: Summary

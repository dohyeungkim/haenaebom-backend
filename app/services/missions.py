"""교육용 미션: 목표, 최종 채점, 시범 대본.

- 채점과 실수 설명은 LLM 없이 코드로 한다. (같은 주문에는 항상 같은 결과·같은 설명)
- 시범 대본은 키오스크 화면 요소의 data-demo 이름(target)으로 된 탭 순서다.
  React가 이 순서대로 가짜 커서를 움직여 '시범 영상'처럼 재생한다.
"""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.services.i18n import Ko
from app.services.menu import Menu, load_menu

MISSIONS_PATH = Path(__file__).resolve().parent.parent / "data" / "missions.json"
DEFAULT_DINE = "dine_in"  # 미션에 매장/포장 조건이 없을 때 시범에서 고르는 쪽
DEFAULT_PAY = "card"  # 미션에 결제 방법 조건이 없을 때 시범에서 고르는 쪽


@dataclass
class GoalLine:
    menu_id: str
    quantity: int
    options: dict[str, str]  # 반드시 맞춰야 하는 옵션만


@dataclass
class Mission:
    id: str
    level: int
    title: str
    instruction: str
    items: list[GoalLine]
    dine_option: str | None
    points: bool | None = None          # True: 적립해야 함 / False: 적립하지 않아야 함 / None: 상관없음
    payment_method: str | None = None   # "card" / "qr" / None: 상관없음
    en: dict | None = None              # {"title": ..., "instruction": ...}

    def text(self, lang: str) -> tuple[str, str]:
        """(제목, 미션 문장)을 그 언어로. 번역이 없으면 한국어."""
        if lang != "ko" and self.en:
            return self.en.get("title", self.title), self.en.get("instruction", self.instruction)
        return self.title, self.instruction


@dataclass
class CartLine:
    menu_id: str
    quantity: int
    options: dict[str, str]  # 키오스크가 보낸 그대로 (data-demo 줄 이름에 쓰임)
    norm: dict[str, str]     # 기본값까지 채운 옵션 (비교에 쓰임)

    @property
    def key(self) -> str:
        return line_key(self.menu_id, self.options)


def line_key(menu_id: str, options: dict[str, str]) -> str:
    """장바구니 한 줄의 이름. 예: americano.temp-ice / vanilla_latte.sweetness-less.temp-ice"""
    return menu_id + "".join(f".{k}-{v}" for k, v in sorted(options.items()))


def to_cart_lines(menu: Menu, items: list) -> list[CartLine]:
    return [
        CartLine(i.menu_id, i.quantity, dict(i.options), menu.normalize_options(menu.items[i.menu_id], i.options))
        for i in items if i.menu_id in menu.items
    ]


def matches(opts: dict, g: GoalLine) -> bool:
    return all(opts.get(k) == v for k, v in g.options.items())


@lru_cache
def load_missions() -> dict[str, Mission]:
    raw = json.loads(MISSIONS_PATH.read_text(encoding="utf-8"))
    menu = load_menu()
    missions: dict[str, Mission] = {}
    for m in raw["missions"]:
        items = []
        for g in m["goal"]["items"]:
            item = menu.items[g["menu_id"]]  # 없는 메뉴면 서버 시작 때 바로 실패
            for k, v in g.get("options", {}).items():
                if v not in item.options.get(k, []):
                    raise ValueError(f"미션 {m['id']}: {item.id}에 {k}={v} 옵션이 없음")
            items.append(GoalLine(g["menu_id"], int(g["quantity"]), g.get("options", {})))
        goal = m["goal"]
        if goal.get("payment_method") not in (None, *Ko.PAY):
            raise ValueError(f"미션 {m['id']}: payment_method는 card/qr 중 하나")
        if goal.get("points") not in (None, True, False):
            raise ValueError(f"미션 {m['id']}: points는 true/false/null")
        missions[m["id"]] = Mission(
            m["id"], int(m["level"]), m["title"], m["instruction"], items, goal.get("dine_option"),
            goal.get("points"), goal.get("payment_method"), m.get("en"),
        )
    return missions


def next_mission_id(mission_id: str) -> str | None:
    ids = list(load_missions())
    i = ids.index(mission_id)
    return ids[i + 1] if i + 1 < len(ids) else None


def goal_name(menu: Menu, g: GoalLine) -> str:
    return menu.display_name(menu.items[g.menu_id], g.options)


def mission_public(menu: Menu, m: Mission) -> dict:
    title, instruction = m.text(menu.lang)
    return {
        "id": m.id, "level": m.level, "title": title, "instruction": instruction,
        "goal": {
            "items": [{"menu_id": g.menu_id, "quantity": g.quantity, "options": g.options,
                       "name": goal_name(menu, g)} for g in m.items],
            "dine_option": m.dine_option,
            "points": m.points,
            "payment_method": m.payment_method,
        },
    }


def _opts_text(menu: Menu, options: dict[str, str]) -> str:
    return menu.t.opts([menu.value_label(k, v) for k, v in options.items()])


# ---------------------------------------------------------------- 최종 채점


def grade(menu: Menu, m: Mission, lines: list[CartLine], dine_option: str | None,
          points_saved: bool | None = None, payment_method: str | None = None) -> list[dict]:
    """주문과 미션 목표를 비교해 실수 목록을 돌려준다. 빈 목록이면 성공."""
    t = menu.t
    mistakes: list[dict] = []
    goal_ids = {g.menu_id for g in m.items}
    missing: list[GoalLine] = []
    for g in m.items:
        name = menu.items[g.menu_id].name
        same_menu = [ln for ln in lines if ln.menu_id == g.menu_id]
        if not same_menu:
            missing.append(g)
            continue
        right_qty = sum(ln.quantity for ln in same_menu if matches(ln.norm, g))
        others = [x for x in m.items if x.menu_id == g.menu_id and x is not g]
        wrong = [ln for ln in same_menu if not matches(ln.norm, g) and not any(matches(ln.norm, x) for x in others)]
        if wrong:
            want, got = _opts_text(menu, g.options), _opts_text(menu, {k: wrong[0].norm.get(k) for k in g.options})
            mistakes.append({"type": "wrong_option", "menu_id": g.menu_id, "expected": want, "actual": got,
                             "message": t.wrong_option(name, want, got)})
            # 옵션이 틀려도 잔 수가 다르면 따로 알린다 (옵션만 고치고 잔 수를 그대로 두면 또 틀리므로)
            total = right_qty + sum(ln.quantity for ln in wrong)
            if total != g.quantity:
                mistakes.append(_wrong_quantity(menu, g, name, total))
        elif right_qty != g.quantity:
            mistakes.append(_wrong_quantity(menu, g, name, right_qty))

    extra_ids: list[str] = []
    for ln in lines:
        if ln.menu_id not in goal_ids and ln.menu_id not in extra_ids:
            extra_ids.append(ln.menu_id)
    while missing and extra_ids:  # 빠진 메뉴 + 미션에 없는 메뉴 = 다른 메뉴를 고름
        g, wrong_id = missing.pop(0), extra_ids.pop(0)
        want, got = menu.items[g.menu_id].name, menu.items[wrong_id].name
        mistakes.append({"type": "wrong_menu", "menu_id": g.menu_id, "expected": want, "actual": got,
                         "message": t.wrong_menu(want, got)})
        # 메뉴가 틀려도 잔 수가 다르면 따로 알린다 (메뉴만 바꾸고 잔 수를 그대로 두면 또 틀리므로)
        got_qty = sum(ln.quantity for ln in lines if ln.menu_id == wrong_id)
        if got_qty != g.quantity:
            mistakes.append(_wrong_quantity(menu, g, want, got_qty, contrast=True))
    for g in missing:
        name = menu.items[g.menu_id].name
        mistakes.append({"type": "missing_item", "menu_id": g.menu_id, "expected": goal_name(menu, g),
                         "actual": None, "message": t.missing_item(name)})
    for mid in extra_ids:
        name = menu.items[mid].name
        mistakes.append({"type": "extra_item", "menu_id": mid, "expected": None, "actual": name,
                         "message": t.extra_item(name)})
    if m.dine_option and dine_option != m.dine_option:
        want, got = t.DINE[m.dine_option], t.DINE.get(dine_option or "", t.NOT_CHOSEN)
        mistakes.append({"type": "wrong_dine_option", "menu_id": None, "expected": want, "actual": got,
                         "message": t.wrong_choice(want, got)})
    # 적립하지 않아야 하는 미션은 '적립했을 때'만 틀림 (값을 보내지 않는 키오스크도 통과)
    if (m.points is True and points_saved is not True) or (m.points is False and points_saved is True):
        want, got = t.POINTS[m.points], t.POINTS[bool(points_saved)]
        mistakes.append({"type": "wrong_points", "menu_id": None, "expected": want, "actual": got,
                         "message": t.wrong_choice(want, got)})
    if m.payment_method and payment_method != m.payment_method:
        want, got = t.PAY[m.payment_method], t.PAY.get(payment_method or "", t.NOT_CHOSEN)
        mistakes.append({"type": "wrong_payment", "menu_id": None, "expected": want, "actual": got,
                         "message": t.wrong_payment(want, got)})
    return mistakes


def _wrong_quantity(menu: Menu, g: GoalLine, name: str, actual: int, contrast: bool = False) -> dict:
    u = menu.unit(g.menu_id)
    return {"type": "wrong_quantity", "menu_id": g.menu_id,
            "expected": menu.t.qty(g.quantity, u), "actual": menu.t.qty(actual, u),
            "message": menu.t.wrong_quantity(name, g.quantity, actual, u, contrast)}


# ---------------------------------------------------------------- 시범 단계


def step(screen: str, target: str, say: str) -> dict:
    return {"screen": screen, "action": "tap", "target": target, "say": say}


def add_item_steps(menu: Menu, g: GoalLine, from_category: str | None = None) -> list[dict]:
    """메뉴 화면에서 목표 메뉴 하나를 담기까지의 단계."""
    item = menu.items[g.menu_id]
    steps = []
    if from_category != item.category:
        steps.append(step("menu", f"category:{item.category}", menu.t.say_category(menu.category_label(item.category))))
    steps.append(step("menu", f"menu:{item.id}", menu.t.say_menu(item.name)))
    steps += sheet_steps(menu, g, {}, 1)
    return steps


def sheet_steps(menu: Menu, g: GoalLine, chosen: dict[str, str], quantity: int) -> list[dict]:
    """상세 시트가 열린 상태에서 옵션·수량을 맞추고 담기까지의 단계."""
    t = menu.t
    item = menu.items[g.menu_id]
    steps = []
    for opt, value in g.options.items():
        if len(item.options.get(opt, [])) > 1 and chosen.get(opt) != value:
            steps.append(step("option", f"option:{opt}:{value}", t.say_option(menu.value_label(opt, value))))
    for n in range(quantity + 1, g.quantity + 1):
        steps.append(step("option", "qty:plus", t.say_qty(True, n, item.unit)))
    for n in range(quantity - 1, g.quantity - 1, -1):
        steps.append(step("option", "qty:minus", t.say_qty(False, n, item.unit)))
    steps.append(step("option", "add-to-cart", t.say_add))
    return steps


def points_steps(menu: Menu, save: bool) -> list[dict]:
    """적립 화면. 적립할 때는 번호판을 열고 번호를 누른 뒤 [적립하기]."""
    t = menu.t
    if not save:
        return [step("points", "points:skip", t.say_press(t.POINTS[False]))]
    return [
        step("points", "points:yes", t.say_press(t.POINTS[True])),
        step("points", "points:key:1", t.say_points_key),
        step("points", "points:save", t.say_points_save),
    ]


def dine_step(menu: Menu, dine_option: str) -> dict:
    return step("dine", f"dine:{dine_option}", menu.t.say_option(menu.t.DINE[dine_option]))


def submit_step(menu: Menu) -> dict:
    return step("confirm", "confirm:submit", menu.t.say_submit)


def demo_script(menu: Menu, m: Mission, mistakes: list[dict] | None = None) -> dict:
    """처음부터 끝까지 정답 순서 (매장/포장 → 메뉴 → 주문 확인 → 적립 → 결제).
    틀린 부분이 있으면 그 단계를 focus_step으로 표시한다."""
    t = menu.t
    steps: list[dict] = []
    focus: int | None = None
    first = (mistakes or [None])[0]

    def mark(is_focus: bool) -> None:
        nonlocal focus
        if is_focus and focus is None:
            focus = len(steps) - 1

    def about(menu_id: str | None, *types: str) -> bool:
        return bool(first) and first["type"] in types and (menu_id is None or first["menu_id"] == menu_id)

    if m.dine_option:
        steps.append(dine_step(menu, m.dine_option))
        mark(about(None, "wrong_dine_option"))
    else:
        steps.append({**dine_step(menu, DEFAULT_DINE), "say": t.say_dine_any(t.DINE[DEFAULT_DINE])})

    category = None
    for g in m.items:
        for s in add_item_steps(menu, g, category):
            steps.append(s)
            target = s["target"]
            mark((target.startswith("menu:") and about(g.menu_id, "wrong_menu", "missing_item"))
                 or (target.startswith("option:") and about(g.menu_id, "wrong_option"))
                 or (target == "qty:plus" and about(g.menu_id, "wrong_quantity"))
                 or (target == "add-to-cart" and g.quantity == 1 and about(g.menu_id, "wrong_quantity")))
        category = menu.items[g.menu_id].category
    steps.append(step("cart", "cart:open", t.say_cart_check))
    mark(about(None, "extra_item"))
    steps.append(step("cart", "cart:checkout", t.say_checkout))
    steps.append(submit_step(menu))
    points = points_steps(menu, m.points is True)
    steps.append(points[0])
    mark(about(None, "wrong_points"))  # 적립할지 고르는 첫 단계를 강조
    steps.extend(points[1:])
    pay = m.payment_method or DEFAULT_PAY
    steps.append(step("pay", f"pay:{pay}", t.say_option(t.PAY[pay])))
    mark(about(None, "wrong_payment"))
    steps.append(step("pay", "pay:submit", t.say_pay_submit(t.PAY_SUBMIT[pay])))
    return {"focus_step": focus, "steps": steps}

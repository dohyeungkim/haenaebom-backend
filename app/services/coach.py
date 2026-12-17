"""연습 중 코칭: 실시간 시범(요구사항 F-01)과 단계별 힌트(F-03).

흐름
1. analyze(): 지금 장바구니를 미션 목표와 비교해 문제 목록을 만든다 (코드, 항상 같은 결과).
2. 문제마다 '미리 정의된 시범 동작' 후보를 만든다 (빼기 n번, 줄 삭제, 다시 담기, + n번 …).
3. AI(Ollama)는 후보 중 하나를 고르고 안내 문장을 다듬는다. 후보 밖의 답·지연·실패 → 규칙 결과.

문장은 모두 menu.t(언어별 문장 모음, app/services/i18n.py)에서 가져온다.
"""

import json
import re
from dataclasses import dataclass, field

from app.config import Settings
from app.services import llm
from app.services.menu import Menu
from app.services.missions import (
    CartLine, GoalLine, Mission, add_item_steps, dine_step, goal_name, matches, sheet_steps, step, submit_step,
)

# 학습자가 지금 '틀린 상태'인 문제 (담는 즉시 시범) / 아직 '덜 한' 문제 (주문하기를 누를 때 시범)
WRONG_NOW = ("extra_item", "wrong_option", "over_quantity")
INCOMPLETE = ("under_quantity", "missing_item")
INTERVENE_ON = ("add-to-cart", "cart:checkout")  # + cart:plus:* / cart:minus:* / cart:remove:*


@dataclass
class Action:
    id: str
    label: str              # AI에게 보여 줄 설명
    steps: list[dict]       # 시범 대본
    target: str             # 시범 뒤 학습자가 직접 누를 버튼
    instruction: str        # 시범 뒤 보여 줄 문장 ("이제 직접 …")
    hint: str = ""          # 힌트 2단계 문장 (앞머리 없이). 비면 instruction

    def __post_init__(self) -> None:
        self.hint = self.hint or self.instruction


@dataclass
class Problem:
    type: str
    menu_id: str | None
    message: str            # 무엇이 틀렸는지 (학습자에게 보여 줌)
    clue: str               # 힌트 1단계: 생각할 거리만
    actions: list[Action] = field(default_factory=list)


# ---------------------------------------------------------------- 시범 동작 만들기


def _open(menu: Menu) -> dict:
    return step("cart", "cart:open", menu.t.say_open_cart)


def _try(menu: Menu, text: str) -> tuple[str, str]:
    """(시범 뒤 문장, 힌트 문장)"""
    return menu.t.now(text), text


def act_line_qty(menu: Menu, ln: CartLine, times: int, plus: bool) -> Action:
    t = menu.t
    name = menu.display_name(menu.items[ln.menu_id], ln.norm)
    target = f"cart:{'plus' if plus else 'minus'}:{ln.key}"
    steps = [_open(menu)] + [step("cart", target, t.say_line_qty(plus, name, menu.unit(ln.menu_id)))
                             for _ in range(times)]
    return Action(f"{'plus' if plus else 'minus'}:{ln.key}", t.label_line_qty(plus, name, times), steps, target,
                  *_try(menu, t.do_line_qty(plus, name, times)))


def act_minus(menu: Menu, ln: CartLine, times: int) -> Action:
    return act_line_qty(menu, ln, times, plus=False)


def act_plus(menu: Menu, ln: CartLine, times: int) -> Action:
    return act_line_qty(menu, ln, times, plus=True)


def act_remove(menu: Menu, ln: CartLine) -> Action:
    t = menu.t
    name = menu.display_name(menu.items[ln.menu_id], ln.norm)
    target = f"cart:remove:{ln.key}"
    return Action(f"remove:{ln.key}", t.label_remove(name),
                  [_open(menu), step("cart", target, t.say_remove(name))], target, *_try(menu, t.do_remove(name)))


def act_replace(menu: Menu, ln: CartLine, g: GoalLine) -> Action:
    t = menu.t
    name = menu.display_name(menu.items[ln.menu_id], ln.norm)
    rm = act_remove(menu, ln)
    return Action(f"replace:{ln.key}", t.label_replace(name, goal_name(menu, g), g.quantity, menu.unit(g.menu_id)),
                  rm.steps + add_item_steps(menu, g), rm.target, t.do_replace(name))


def act_add(menu: Menu, g: GoalLine, ctx: dict) -> Action:
    t = menu.t
    item = menu.items[g.menu_id]
    if ctx.get("open_menu_id") == g.menu_id:  # 이미 그 메뉴의 상세 시트가 열려 있음
        steps = sheet_steps(menu, g, ctx.get("sheet_options") or {}, ctx.get("sheet_quantity") or 1)
    else:
        steps = add_item_steps(menu, g, ctx.get("category"))
    first = steps[0]["target"]
    if first.startswith("category:"):
        text = t.do_find_in_category(menu.category_label(item.category), item.name)
    elif first.startswith("menu:"):
        text = t.do_find(item.name)
    else:  # 예: "'차갑게'를 골라요." → "'차갑게'를 골라 보세요."
        text = t.do_from_say(steps[0]["say"])
    return Action(f"add:{g.menu_id}", t.label_add(goal_name(menu, g), g.quantity, item.unit), steps, first,
                  *_try(menu, text))


# ---------------------------------------------------------------- 분석


def analyze(menu: Menu, m: Mission, lines: list[CartLine], dine_option: str | None,
            ctx: dict | None = None) -> list[Problem]:
    t = menu.t
    ctx = ctx or {}
    problems: list[Problem] = []
    goal_ids = {g.menu_id for g in m.items}

    for ln in lines:
        item = menu.items[ln.menu_id]
        if ln.menu_id not in goal_ids:
            problems.append(Problem("extra_item", ln.menu_id, t.p_extra(item.name), t.clue_extra,
                                    [act_remove(menu, ln)]))
            continue
        goals = [g for g in m.items if g.menu_id == ln.menu_id]
        if not any(matches(ln.norm, g) for g in goals):
            g = goals[0]
            opt = next(k for k, v in g.options.items() if ln.norm.get(k) != v)
            problems.append(Problem(
                "wrong_option", ln.menu_id,
                t.p_option(item.name, menu.value_label(opt, g.options[opt]), menu.value_label(opt, ln.norm.get(opt, ""))),
                t.clue_option(menu.option_label(opt)),
                [act_replace(menu, ln, g), act_remove(menu, ln)]))

    for g in m.items:
        item = menu.items[g.menu_id]
        right = [ln for ln in lines if ln.menu_id == g.menu_id and matches(ln.norm, g)]
        total = sum(ln.quantity for ln in right)
        if total > g.quantity:
            excess = total - g.quantity
            ln = max(right, key=lambda x: x.quantity)
            # 수량만 넘쳤으면 '−'가 정답이다 (요구사항 F-01 예: 빼기 버튼 시범). 삭제는 다시 담아야 해서 후보에서 뺀다.
            # 줄 하나가 통째로 넘친 경우(다른 줄에 이미 충분히 담김)에만 삭제
            actions = [act_minus(menu, ln, excess)] if ln.quantity > excess else [act_remove(menu, ln)]
            problems.append(Problem("over_quantity", g.menu_id, t.p_over(item.name, g.quantity, total, item.unit),
                                    t.clue_over(item.unit), actions))
        elif 0 < total < g.quantity:
            ln = right[0]
            problems.append(Problem("under_quantity", g.menu_id, t.p_under(item.name, g.quantity, total, item.unit),
                                    t.clue_under(item.unit), [act_plus(menu, ln, g.quantity - total)]))
        elif total == 0 and not any(p.menu_id == g.menu_id for p in problems):
            problems.append(Problem("missing_item", g.menu_id, t.p_missing(goal_name(menu, g)), t.clue_missing,
                                    [act_add(menu, g, ctx)]))

    if m.dine_option and dine_option != m.dine_option and ctx.get("screen") == "confirm":
        want = t.DINE[m.dine_option]
        # 주문 확인 화면에는 지금 고른 쪽과 [바꾸기]가 붙은 버튼(예: '매장 바꾸기')이 있다
        text = t.do_dine_chip(dine_option, m.dine_option) if dine_option in t.DINE_CHIP else t.do_press(want)
        problems.append(Problem(
            "wrong_dine_option", None, t.p_dine(want), t.clue_dine,
            [Action(f"dine:{m.dine_option}", t.label_choose(want), [dine_step(menu, m.dine_option)],
                    f"dine:{m.dine_option}", *_try(menu, text))]))

    order = {k: i for i, k in enumerate([*WRONG_NOW, *INCOMPLETE, "wrong_dine_option"])}
    return sorted(problems, key=lambda p: order[p.type])


def next_step(menu: Menu, m: Mission, lines: list[CartLine], dine_option: str | None,
              ctx: dict) -> tuple[Problem | None, Action]:
    """힌트용: 지금 해야 할 일 하나. 문제가 없으면 다음 화면으로 가는 버튼."""
    t = menu.t
    problems = analyze(menu, m, lines, dine_option, ctx)
    if problems:
        return problems[0], problems[0].actions[0]
    if ctx.get("screen") == "confirm":
        return None, Action("submit", t.label_press(t.submit_btn), [submit_step(menu)], "confirm:submit", t.do_submit)
    target = "cart:checkout"
    return None, Action("checkout", t.label_press(t.checkout_btn),
                        [_open(menu), step("cart", target, t.say_checkout)], target, t.do_checkout)


def situation_key(screen: str, lines: list[CartLine], dine_option: str | None, ctx: dict) -> str:
    return json.dumps({
        "screen": screen,
        "cart": sorted((ln.key, ln.quantity) for ln in lines),
        "dine": dine_option,
        "open": ctx.get("open_menu_id"), "sheet": ctx.get("sheet_options"), "qty": ctx.get("sheet_quantity"),
    }, sort_keys=True, ensure_ascii=False)


def _summary(menu: Menu, m: Mission, lines: list[CartLine], dine_option: str | None) -> dict:
    t = menu.t
    return {
        "mission": m.text(menu.lang)[1],
        "goal": [f"{goal_name(menu, g)} {t.qty(g.quantity, menu.unit(g.menu_id))}" for g in m.items]
                + ([t.DINE[m.dine_option]] if m.dine_option else [])
                + ([t.goal_points(m.points)] if m.points is not None else [])
                + ([t.goal_pay(t.PAY[m.payment_method])] if m.payment_method else []),
        "cart": [f"{menu.display_name(menu.items[ln.menu_id], ln.norm)} {t.qty(ln.quantity, menu.unit(ln.menu_id))}"
                 for ln in lines],
        "dine_option": t.DINE.get(dine_option or "", t.NOT_CHOSEN),
    }


# ---------------------------------------------------------------- AI 문장 검사

_QUOTED_SENTENCE = {"ko": re.compile(r"요\.?['’]"), "en": re.compile(r"[.!?]['’]")}


def _sentence(menu: Menu, raw: dict, key: str, limit: int) -> str | None:
    """AI가 쓴 문장 하나를 검사한다. 비었거나 너무 길면 None. limit은 한국어 기준 글자 수."""
    text = raw.get(key)
    if not isinstance(text, str):
        return None
    text = text.strip().removeprefix(menu.t.NOW)
    if _QUOTED_SENTENCE[menu.lang].search(text):  # 시범 대본 문장을 따옴표째 옮긴 어색한 답 ("'… 눌러요.' 다음으로")
        return None
    return text if 0 < len(text) <= limit * menu.t.LIMIT else None


def _join(*parts: str | None) -> str | None:
    """모든 문장이 괜찮을 때만 이어 붙인다 (하나라도 빠지면 규칙 문장을 쓰도록 None)."""
    return " ".join(parts) if all(parts) else None  # type: ignore[arg-type]


# ---------------------------------------------------------------- 실시간 시범 (F-01)


async def intervene(menu: Menu, m: Mission, lines: list[CartLine], dine_option: str | None,
                    target: str, settings: Settings) -> dict | None:
    """버튼 하나를 누른 직후. 바로잡아야 할 실수가 있으면 시범 하나를 돌려준다."""
    triggered = target in INTERVENE_ON or target.startswith(("cart:plus:", "cart:minus:", "cart:remove:"))
    if not triggered:
        return None
    kinds = WRONG_NOW + (INCOMPLETE if target == "cart:checkout" else ())
    problems = [p for p in analyze(menu, m, lines, dine_option) if p.type in kinds]
    if not problems:
        return None
    p = problems[0]
    chosen, say, source = p.actions[0], menu.t.rule_say(p.message), "rule"
    # 시범은 실수 직후 바로 나와야 한다: 기본은 AI를 기다리지 않는다 (CPU AI는 4~10초, 깨어날 때 20초)
    budget = settings.intervene_llm_timeout_seconds
    use_ai = budget > 0 and llm.enabled(settings)

    result = None if not use_ai else await llm.chat_json(settings, menu.t.TEACHER + menu.t.INTERVENE, {
        **_summary(menu, m, lines, dine_option),
        "pressed": target,
        "mistake": p.message,
        "candidates": [{"id": a.id, "description": a.label, "steps": [s["say"] for s in a.steps]}
                       for a in p.actions],
    }, {
        "type": "object",
        "properties": {"action_id": {"type": "string", "enum": [a.id for a in p.actions]},
                       "what_wrong": {"type": "string"}, "how_fix": {"type": "string"}},
        "required": ["action_id", "what_wrong", "how_fix"],
    }, timeout=budget)
    if result is not None:
        raw, _ = result
        picked = next((a for a in p.actions if a.id == raw.get("action_id")), None)
        if picked is not None:  # 목록에 없는 동작이면 규칙 결과를 쓴다
            chosen, source = picked, "ollama"
            say = _join(_sentence(menu, raw, "what_wrong", 70), _sentence(menu, raw, "how_fix", 80)) or say

    return {
        "mistake": {"type": p.type, "menu_id": p.menu_id, "message": p.message},
        "action_id": chosen.id,
        "say": say,
        "demo": {"focus_step": next(i for i, s in enumerate(chosen.steps) if s["target"] == chosen.target),
                 "steps": chosen.steps},
        "after_demo": chosen.instruction,
        "expected_target": chosen.target,
        "restore": True,
        "source": source,
        "ai_ok": source == "ollama" or not use_ai,  # AI를 일부러 쓰지 않은 것은 실패가 아니다
    }



# ---------------------------------------------------------------- 단계별 힌트 (F-03)


async def hint(menu: Menu, m: Mission, lines: list[CartLine], dine_option: str | None, ctx: dict,
               level: int, question: str | None, settings: Settings) -> dict:
    t = menu.t
    problem, action = next_step(menu, m, lines, dine_option, ctx)
    base = {**_summary(menu, m, lines, dine_option),
            "problem": problem.message if problem else t.no_problem,
            "next_action": action.instruction,
            "screen": ctx.get("screen"),
            "steps": [s["say"] for s in action.steps]}

    if question:
        result = await llm.chat_json(settings, t.TEACHER + t.ASK, {**base, "question": question, "menu": menu.for_prompt()},
                                     {"type": "object", "properties": {"answer": {"type": "string"}},
                                      "required": ["answer"]})
        answer = _sentence(menu, result[0], "answer", 200) if result else None
        ok = answer is not None
        return {"kind": "answer", "level": None, "text": answer if ok else action.instruction,
                "highlight_target": action.target, "demo": None,
                "source": "ollama" if ok else "rule", "ai_ok": ok}

    if level >= 3:
        return {"kind": "hint", "level": 3, "text": t.hint_demo,
                "highlight_target": action.target,
                "demo": {"focus_step": None, "steps": action.steps},
                "source": "rule", "ai_ok": True}

    rule_text = (problem.clue if problem else t.hint_no_problem) if level == 1 else action.hint
    prompt, fields = {1: (t.HINT1, ("check", "why")), 2: (t.HINT2, ("where", "how"))}[level]
    if level == 1:  # 1단계에는 정답 버튼이 담긴 시범 대본을 주지 않는다
        base = {k: v for k, v in base.items() if k not in ("next_action", "steps")}
    result = await llm.chat_json(settings, t.TEACHER + prompt, {**base, "level": level, "example": rule_text},
                                 {"type": "object", "properties": {f: {"type": "string"} for f in fields},
                                  "required": list(fields)})
    text = _join(*(_sentence(menu, result[0], f, 80) for f in fields)) if result else None
    ok = text is not None
    return {"kind": "hint", "level": level, "text": text if ok else rule_text,
            "highlight_target": action.target if level == 2 else None, "demo": None,
            "source": "ollama" if ok else "rule", "ai_ok": ok or not llm.enabled(settings)}

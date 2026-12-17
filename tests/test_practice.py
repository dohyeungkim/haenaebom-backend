import json
import re

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import app
from app.services import llm

ICE_AM = {"menu_id": "americano", "quantity": 1, "options": {"temp": "ice"}}
HOT_AM = {"menu_id": "americano", "quantity": 1, "options": {"temp": "hot"}}
LEMON = {"menu_id": "lemonade", "quantity": 1, "options": {}}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def with_llm(monkeypatch):
    def use(fake):
        monkeypatch.setattr(llm, "_ask_llm", fake)
        app.dependency_overrides[get_settings] = lambda: Settings(
            ollama_base_url="http://fake", database_url="sqlite:///./test.db", intervene_llm_timeout_seconds=5)
    yield use
    app.dependency_overrides.clear()


def start(client, mid="m1", assist=True):
    r = client.post("/practices", json={"mission_id": mid, "assist": assist})
    assert r.status_code == 201, r.text
    return r.json()["practice_id"]


def tap(client, pid, target, items, screen="menu", dine=None, ctx=None):
    r = client.post(f"/practices/{pid}/events", json={
        "target": target, "screen": screen, "cart": {"items": items, "dine_option": dine}, "context": ctx})
    assert r.status_code == 200, r.text
    return r.json()["intervention"]


def hint(client, pid, items, screen="menu", ctx=None, question=None, dine=None):
    r = client.post(f"/practices/{pid}/hints", json={
        "screen": screen, "cart": {"items": items, "dine_option": dine}, "context": ctx, "question": question})
    assert r.status_code == 200, r.text
    return r.json()


def submit(client, pid, items, dine=None, points=None, pay=None):
    r = client.post(f"/practices/{pid}/submit", json={
        "cart": {"items": items, "dine_option": dine}, "points_saved": points, "payment_method": pay})
    assert r.status_code == 200, r.text
    return r.json()


# ---------- 고정 데이터 ----------


def test_catalog(client):
    menu = client.get("/menu").json()
    assert menu["categories"] == ["커피", "음료", "차", "디저트"] and "sold_out" not in menu["items"][0]
    ms = client.get("/missions").json()["missions"]
    assert ms[0]["goal"]["items"][0]["name"] == "차가운 아메리카노"
    demo = client.get("/missions/m1/demo").json()
    assert [s["target"] for s in demo["steps"]] == [
        "dine:dine_in", "category:커피", "menu:americano", "option:temp:ice", "add-to-cart",
        "cart:open", "cart:checkout", "confirm:submit", "points:skip", "pay:card", "pay:submit"]
    say = {s["target"]: s["say"] for s in demo["steps"]}
    assert say["confirm:submit"] == "'결제하기'를 눌러요."  # 화면의 버튼 이름 그대로
    assert say["dine:dine_in"].endswith("'매장에서 먹어요'를 골라요.")
    assert say["points:skip"] == "'적립 안 할게요'를 눌러요."
    assert say["pay:card"] == "'신용·체크카드'를 골라요." and say["pay:submit"] == "'카드 꽂기'를 눌러 결제를 마쳐요."
    assert "주문 완료" not in json.dumps(demo, ensure_ascii=False)
    assert [s["screen"] for s in demo["steps"]][-4:] == ["confirm", "points", "pay", "pay"]
    demo = client.get("/missions/m3/demo").json()  # 매장/포장 조건이 있는 미션은 맨 처음에 그쪽을 고른다
    assert demo["steps"][0] == {"screen": "dine", "action": "tap", "target": "dine:takeout", "say": "'포장해 가요'를 골라요."}
    assert client.post("/practices", json={"mission_id": "zzz"}).status_code == 404


def test_real_ordering_is_gone(client):
    for path in ("/orders", "/voice-order", "/staff/orders", "/display/orders"):
        assert client.post(path, json={}).status_code in (404, 405)


# ---------- 실시간 시범 (F-01) ----------


def test_two_cups_instead_of_one_shows_minus_demo(client):
    """MVP 기준: 한 잔을 주문하려다 두 잔을 담으면 빼기 버튼 시범, 시범 뒤 상태 복원."""
    pid = start(client)
    assert tap(client, pid, "menu:americano", []) is None  # 담기 전 버튼은 개입하지 않음
    iv = tap(client, pid, "add-to-cart", [{**ICE_AM, "quantity": 2}])
    assert iv["mistake"] == {"type": "over_quantity", "menu_id": "americano",
                             "message": "아메리카노를 1잔 주문해야 하는데 2잔이 담겼어요."}
    assert iv["action_id"] == "minus:americano.temp-ice"
    assert [s["target"] for s in iv["demo"]["steps"]] == ["cart:open", "cart:minus:americano.temp-ice"]
    assert iv["demo"]["focus_step"] == 1
    assert iv["expected_target"] == "cart:minus:americano.temp-ice" and iv["restore"] is True
    assert iv["after_demo"] == "이제 직접 차가운 아메리카노 옆 '−' 버튼을 한 번 눌러 보세요."
    assert iv["source"] == "rule"
    # 고치지 않고 다른 버튼을 눌러도 같은 시범을 되풀이하지 않는다
    assert tap(client, pid, "cart:open", [{**ICE_AM, "quantity": 2}]) is None
    assert tap(client, pid, "add-to-cart", [{**ICE_AM, "quantity": 2}]) is None
    # 직접 빼서 고치면 개입 없음
    assert tap(client, pid, "cart:minus:americano.temp-ice", [ICE_AM]) is None
    assert client.get(f"/practices/{pid}").json()["interventions"] == 1


def test_extra_item_and_wrong_option(client):
    pid = start(client)
    iv = tap(client, pid, "add-to-cart", [ICE_AM, LEMON])
    assert iv["mistake"]["type"] == "extra_item" and iv["action_id"] == "remove:lemonade"
    assert iv["expected_target"] == "cart:remove:lemonade"

    pid = start(client)
    iv = tap(client, pid, "add-to-cart", [HOT_AM])
    assert iv["mistake"]["message"] == "아메리카노는 '차갑게'를 골라야 하는데 '따뜻하게'로 담겼어요."
    assert iv["action_id"] == "replace:americano.temp-hot"
    targets = [s["target"] for s in iv["demo"]["steps"]]
    assert targets[:2] == ["cart:open", "cart:remove:americano.temp-hot"] and "option:temp:ice" in targets


def test_checkout_with_missing_item(client):
    pid = start(client, "m5")
    assert tap(client, pid, "add-to-cart", [HOT_AM]) is None  # 아직 덜 담은 건 담는 중에는 괜찮음
    iv = tap(client, pid, "cart:checkout", [HOT_AM])
    assert iv["mistake"]["type"] == "missing_item"
    assert [s["target"] for s in iv["demo"]["steps"]] == [
        "category:음료", "menu:lemonade", "qty:plus", "add-to-cart"]
    assert iv["after_demo"] == "이제 직접 '음료' 메뉴를 누르고 '레몬에이드'를 찾아 눌러 보세요."


def test_assist_off_never_intervenes(client):
    pid = start(client, assist=False)
    assert tap(client, pid, "add-to-cart", [{**ICE_AM, "quantity": 3}]) is None


def test_ai_picks_action_and_falls_back(client, with_llm):
    async def pick_remove(*a):
        return {"action_id": "remove:americano.temp-hot", "what_wrong": "미션은 차가운 아메리카노인데 따뜻한 것이 담겼어요.",
                "how_fix": "장바구니에서 '삭제'를 누르면 돼요. 제가 보여 드릴게요."}

    with_llm(pick_remove)
    pid = start(client)
    iv = tap(client, pid, "add-to-cart", [HOT_AM])  # 온도 틀림: 후보는 '지우고 다시 담기' / '지우기'
    assert iv["source"] == "ollama" and iv["action_id"] == "remove:americano.temp-hot"
    assert iv["say"] == "미션은 차가운 아메리카노인데 따뜻한 것이 담겼어요. 장바구니에서 '삭제'를 누르면 돼요. 제가 보여 드릴게요."
    assert iv["ai_ok"]

    async def pick_minus(*a):
        return {"action_id": "minus:americano.temp-ice", "what_wrong": "1잔만 필요한데 2잔이 담겼어요.", "how_fix": ""}

    with_llm(pick_minus)  # 수량 초과는 '−' 하나뿐이라 AI는 문장만 다듬는다
    iv = tap(client, start(client), "add-to-cart", [{**ICE_AM, "quantity": 2}])
    assert iv["action_id"] == "minus:americano.temp-ice" and iv["source"] == "ollama"
    assert iv["say"] == "아메리카노를 1잔 주문해야 하는데 2잔이 담겼어요. 바로잡는 방법을 보여 드릴게요."  # 문장 하나가 비면 규칙 문장

    async def invented(*a):
        return {"action_id": "press:everything", "what_wrong": "아무거나", "how_fix": "아무거나"}

    with_llm(invented)
    pid = start(client)
    iv = tap(client, pid, "add-to-cart", [{**ICE_AM, "quantity": 2}])
    assert iv["source"] == "rule" and iv["action_id"] == "minus:americano.temp-ice" and not iv["ai_ok"]


# ---------- 단계별 힌트 (F-03) ----------


def test_hint_levels_escalate_and_reset(client):
    """MVP 기준: 첫 요청 '몇 잔이 담겼는지', 두 번째 '빼기 버튼을 한 번'."""
    pid = start(client)
    two = [{**ICE_AM, "quantity": 2}]
    h1 = hint(client, pid, two)
    assert (h1["level"], h1["text"], h1["highlight_target"]) == (1, "몇 잔이 담겼는지 장바구니를 확인해 보세요.", None)
    h2 = hint(client, pid, two)
    assert h2["level"] == 2 and h2["text"] == "차가운 아메리카노 옆 '−' 버튼을 한 번 눌러 보세요."
    assert h2["highlight_target"] == "cart:minus:americano.temp-ice"
    h3 = hint(client, pid, two)
    assert h3["level"] == 3 and h3["demo"]["steps"][-1]["target"] == "cart:minus:americano.temp-ice"
    assert hint(client, pid, two)["level"] == 3
    # 상황이 바뀌면 1단계부터
    h = hint(client, pid, [ICE_AM])
    assert h["level"] == 1 and "다음 단계" in h["text"]
    h = hint(client, pid, [ICE_AM])
    assert h["highlight_target"] == "cart:checkout"
    assert client.get(f"/practices/{pid}").json()["hints_used"] == 6


def test_hint_uses_open_option_sheet(client):
    pid = start(client)
    ctx = {"open_menu_id": "americano", "sheet_options": {"temp": "hot"}, "sheet_quantity": 1}
    hint(client, pid, [], screen="option", ctx=ctx)
    h = hint(client, pid, [], screen="option", ctx=ctx)
    assert h["highlight_target"] == "option:temp:ice" and h["text"] == "'차갑게'를 골라 보세요."


def test_hint_on_confirm_screen_for_dine_option(client):
    pid = start(client, "m3")
    cart = [{"menu_id": "strawberry_latte", "quantity": 1, "options": {}}]
    hint(client, pid, cart, screen="confirm", dine="dine_in")
    h = hint(client, pid, cart, screen="confirm", dine="dine_in")
    assert h["highlight_target"] == "dine:takeout"
    assert h["text"] == "'매장 바꾸기'를 눌러 포장으로 바꿔 보세요."  # 주문 확인 화면의 버튼 글자
    hint(client, pid, cart, screen="confirm", dine="takeout")
    h = hint(client, pid, cart, screen="confirm", dine="takeout")
    assert h["highlight_target"] == "confirm:submit" and "결제하기" in h["text"]
    h = hint(client, pid, cart, screen="confirm", dine="takeout")
    assert h["level"] == 3 and h["demo"]["steps"][-1]["say"] == "'결제하기'를 눌러요."


def test_ai_hint_and_question(client, with_llm):
    seen = []

    async def fake(client_, settings, system, user, schema):
        seen.append(json.loads(user))
        if "answer" in schema["properties"]:
            return {"answer": "빼기 버튼은 음료 옆 '−' 버튼이에요. 한 번 눌러 1잔으로 맞춰 보세요."}
        if "check" in schema["properties"]:
            return {"check": "장바구니에 몇 잔 있는지 세어 보세요.", "why": "미션에서 몇 잔이라고 했는지 떠올려 보세요."}
        return {"where": "장바구니의 아메리카노 옆에 '−'가 있어요.", "how": "한 번 누르면 1잔이 돼요."}

    with_llm(fake)
    pid = start(client)
    two = [{**ICE_AM, "quantity": 2}]
    h = hint(client, pid, two)
    assert h["source"] == "ollama"
    assert h["text"] == "장바구니에 몇 잔 있는지 세어 보세요. 미션에서 몇 잔이라고 했는지 떠올려 보세요."
    assert "steps" not in seen[-1] and "next_action" not in seen[-1]  # 1단계에는 정답 버튼을 주지 않는다
    a = hint(client, pid, two, question="빼기 버튼이 어디 있어요?")
    assert a["kind"] == "answer" and a["text"] == "빼기 버튼은 음료 옆 '−' 버튼이에요. 한 번 눌러 1잔으로 맞춰 보세요."
    assert seen[-1]["steps"][-1] == "차가운 아메리카노 옆 '−'를 눌러 한 잔을 빼요."
    assert a["highlight_target"] == "cart:minus:americano.temp-ice"
    h2 = hint(client, pid, two)
    assert h2["level"] == 2  # 질문은 힌트 단계를 올리지 않는다
    assert h2["text"] == "장바구니의 아메리카노 옆에 '−'가 있어요. 한 번 누르면 1잔이 돼요."

    async def boom(*a):
        raise TimeoutError

    with_llm(boom)
    h = hint(client, pid, [ICE_AM])  # 새 상황의 1단계: AI 실패 → 기본 문구, ai_ok=false
    assert h["source"] == "rule" and not h["ai_ok"] and h["level"] == 1
    assert h["text"] == "담은 메뉴가 미션과 같다면 다음 단계로 넘어가 보세요."
    h = hint(client, pid, two)  # 3단계 시범은 AI 없이 바로
    assert h["level"] == 3 and h["demo"] is not None


# ---------- 채점·재도전 ----------


def test_submit_fail_then_pass(client):
    pid = start(client)
    r = submit(client, pid, [{**ICE_AM, "quantity": 2}])
    assert not r["passed"] and r["attempt_no"] == 1 and r["practice_order_number"] is None
    assert r["mistakes"][0]["message"] == "아메리카노를 1잔 주문해야 하는데 2잔을 담으셨어요."
    assert r["demo"]["steps"][r["demo"]["focus_step"]]["target"] == "add-to-cart"
    r = submit(client, pid, [ICE_AM])
    assert r["passed"] and r["attempt_no"] == 2 and r["message"] == "해내셨어요! 이번엔 성공이에요."
    assert re.fullmatch(r"\d{3}", r["practice_order_number"]) and r["next_mission_id"] == "m2"
    s = r["summary"]
    assert s["passed"] and s["attempts"] == 2 and s["practice_order_number"] == r["practice_order_number"]
    # 성공 후에는 실시간 시범을 하지 않음
    assert tap(client, pid, "add-to-cart", [{**ICE_AM, "quantity": 2}]) is None


@pytest.mark.parametrize("items,dine,mid,message", [
    ([{"menu_id": "cafe_latte", "quantity": 1, "options": {"temp": "ice"}}], None, "m1",
     "아메리카노 대신 카페라떼를 고르셨어요."),
    ([HOT_AM], None, "m1", "아메리카노는 '차갑게'를 골라야 하는데 '따뜻하게'를 고르셨어요."),
    ([ICE_AM, LEMON], None, "m1", "미션에 없는 레몬에이드를 담으셨어요."),
    ([{"menu_id": "strawberry_latte", "quantity": 1}], "dine_in", "m3",
     "'포장해 가요'를 골라야 하는데 '매장에서 먹어요'를 고르셨어요."),
])
def test_grading_messages(client, items, dine, mid, message):
    r = submit(client, start(client, mid), items, dine)
    assert not r["passed"] and r["mistakes"][0]["message"] == message


def test_wrong_menu_or_option_also_reports_quantity(client):
    """메뉴나 옵션이 틀려도 잔 수가 다르면 함께 알린다 (프론트 요청 3)."""
    r = submit(client, start(client, "m2"), [{**HOT_AM}])  # 따뜻한 카페라떼 2잔 ← 따뜻한 아메리카노 1잔
    assert [x["message"] for x in r["mistakes"]] == [
        "카페라떼 대신 아메리카노를 고르셨어요.", "카페라떼는 2잔 주문해야 하는데 1잔을 담으셨어요."]
    assert r["demo"]["steps"][r["demo"]["focus_step"]]["target"] == "menu:cafe_latte"
    r = submit(client, start(client, "m2"), [{"menu_id": "cafe_latte", "quantity": 1, "options": {"temp": "ice"}}])
    assert [x["type"] for x in r["mistakes"]] == ["wrong_option", "wrong_quantity"]
    assert r["mistakes"][1]["message"] == "카페라떼를 2잔 주문해야 하는데 1잔을 담으셨어요."
    # 잔 수가 맞으면 메뉴·옵션만 알린다
    r = submit(client, start(client, "m2"), [{**HOT_AM, "quantity": 2}])
    assert [x["type"] for x in r["mistakes"]] == ["wrong_menu"]


def test_tap_on_new_flow_screens(client):
    pid = start(client)
    for target, screen in (("dine:dine_in", "menu"), ("points:skip", "pay"), ("pay:card", "pay")):
        assert tap(client, pid, target, [ICE_AM], screen=screen) is None


# ---------- 디저트·늘어난 옵션 ----------


def test_menu_has_desserts_units_and_option_prices(client):
    menu = client.get("/menu").json()
    assert menu["categories"] == ["커피", "음료", "차", "디저트"]
    items = {i["id"]: i for i in menu["items"]}
    assert items["madeleine"]["unit"] == "개" and items["americano"]["unit"] == "잔"
    assert items["croissant"]["options"] == {"warm": ["no", "yes"]}
    assert set(items["cafe_latte"]["options"]) == {"temp", "size", "shot", "milk", "syrup"}
    assert items["chamomile"]["options"]["honey"] == ["none", "add"]
    defs = menu["option_defs"]
    assert defs["milk"]["values"]["oat"] == {"label": "오트 우유", "adj": "", "price": 500}
    assert "price" not in defs["milk"]["values"]["whole"] and defs["size"]["default"] == "regular"


def test_dessert_counts_in_gae(client):
    two = [{"menu_id": "madeleine", "quantity": 2, "options": {}}]
    r = submit(client, start(client, "m16"), two)
    assert r["mistakes"][0]["message"] == "마들렌을 1개 주문해야 하는데 2개를 담으셨어요."
    iv = tap(client, start(client, "m16"), "add-to-cart", two)
    assert iv["mistake"]["message"] == "마들렌을 1개 주문해야 하는데 2개가 담겼어요."
    assert iv["demo"]["steps"][-1]["say"] == "마들렌 옆 '−'를 눌러 한 개를 빼요."
    h = hint(client, start(client, "m16"), two)
    assert h["text"] == "몇 개가 담겼는지 장바구니를 확인해 보세요."
    steps = client.get("/missions/m16/demo").json()["steps"]
    assert [s["target"] for s in steps][1:4] == ["category:디저트", "menu:madeleine", "add-to-cart"]


def test_new_options_in_demo_and_grading(client):
    steps = client.get("/missions/m17/demo").json()["steps"]
    targets = [s["target"] for s in steps]
    assert {"option:temp:hot", "option:milk:oat", "option:size:large"} <= set(targets)
    whole = {"menu_id": "cafe_latte", "quantity": 1, "options": {"temp": "hot", "size": "large", "milk": "whole"}}
    r = submit(client, start(client, "m17"), [whole])
    assert r["mistakes"][0]["type"] == "wrong_option"
    assert r["mistakes"][0]["message"] == "카페라떼는 '따뜻하게, 오트 우유, 크게 (라지)'를 골라야 하는데 '따뜻하게, 일반 우유, 크게 (라지)'를 고르셨어요."
    steps = client.get("/missions/m20/demo").json()["steps"]
    assert any(s["target"] == "option:warm:yes" and s["say"] == "'따뜻하게 데워서'를 골라요." for s in steps)


# ---------- 적립·결제 ----------


def test_points_mission(client):
    cart = [ICE_AM, {"menu_id": "choco_cookie", "quantity": 1, "options": {}}]
    r = submit(client, start(client, "m18"), cart, points=False, pay="card")
    assert [x["type"] for x in r["mistakes"]] == ["wrong_points"]
    assert r["mistakes"][0]["message"] == "'적립할게요'를 골라야 하는데 '적립 안 할게요'를 고르셨어요."
    steps = r["demo"]["steps"]
    assert [s["target"] for s in steps][-5:] == ["points:yes", "points:key:1", "points:save", "pay:card", "pay:submit"]
    assert steps[r["demo"]["focus_step"]]["target"] == "points:yes"
    assert submit(client, start(client, "m18"), cart, points=True, pay="qr")["passed"]  # 결제 방법은 상관없음
    assert client.get("/missions/m18").json()["goal"]["points"] is True


def test_payment_mission(client):
    cart = [{"menu_id": "strawberry_latte", "quantity": 1, "options": {}},
            {"menu_id": "cheesecake", "quantity": 1, "options": {}}]
    r = submit(client, start(client, "m19"), cart, "takeout", pay="card")
    assert [x["message"] for x in r["mistakes"]] == ["결제는 '간편결제'를 골라야 하는데 '신용·체크카드'를 고르셨어요."]
    steps = r["demo"]["steps"]
    assert steps[r["demo"]["focus_step"]] == {"screen": "pay", "action": "tap", "target": "pay:qr", "say": "'간편결제'를 골라요."}
    assert steps[-1]["say"] == "'바코드 보여 주기'를 눌러 결제를 마쳐요."
    assert submit(client, start(client, "m19"), cart, "takeout", True, "qr")["passed"]  # 적립은 상관없음


def test_no_points_mission(client):
    cart = [{"menu_id": "decaf_americano", "quantity": 2, "options": {"temp": "hot"}},
            {"menu_id": "croissant", "quantity": 1, "options": {"warm": "yes"}}]
    assert submit(client, start(client, "m20"), cart, "dine_in", None, "qr")["passed"]  # 값을 안 보내도 '적립 안 함'
    r = submit(client, start(client, "m20"), cart, "dine_in", True, "qr")
    assert r["mistakes"][0]["message"] == "'적립 안 할게요'를 골라야 하는데 '적립할게요'를 고르셨어요."


def test_unknown_menu_is_422(client):
    pid = start(client)
    r = client.post(f"/practices/{pid}/submit", json={"cart": {"items": [{"menu_id": "pizza", "quantity": 1}]}})
    assert r.status_code == 422


# ---------- 모든 미션 자동 점검 (미션을 추가할 때마다 함께 검사됨) ----------

from app.services.menu import load_menu  # noqa: E402
from app.services.missions import load_missions  # noqa: E402

ALL = list(load_missions().values())


def _perfect_cart(m):
    menu = load_menu()
    return [{"menu_id": g.menu_id, "quantity": g.quantity,
             "options": menu.normalize_options(menu.items[g.menu_id], g.options)} for g in m.items]


def test_mission_count_and_levels(client):
    ms = client.get("/missions").json()["missions"]
    assert len(ms) == 26
    levels = [m["level"] for m in ms]
    assert levels == sorted(levels)  # 레벨 순서대로 이어진다


@pytest.mark.parametrize("m", ALL, ids=[m.id for m in ALL])
def test_every_mission_is_playable(client, m):
    menu = load_menu()
    cart = _perfect_cart(m)
    # 정답 장바구니는 실시간 개입 없이 통과
    pid = start(client, m.id)
    assert tap(client, pid, "add-to-cart", cart) is None
    assert tap(client, pid, "cart:checkout", cart) is None
    r = submit(client, pid, cart, m.dine_option, m.points, m.payment_method)
    assert r["passed"], r["mistakes"]
    # 전체 시범: 모든 단계가 실제 메뉴·옵션을 가리키고, 필수 옵션을 빠짐없이 고른다
    demo = client.get(f"/missions/{m.id}/demo").json()
    targets = [s["target"] for s in demo["steps"]]
    assert targets[-1] == "pay:submit" and "cart:checkout" in targets and "confirm:submit" in targets
    assert targets[0] == f"dine:{m.dine_option or 'dine_in'}"
    for t in targets:
        kind, _, rest = t.partition(":")
        if kind == "menu":
            assert rest in menu.items
        if kind == "option":
            name, value = rest.split(":")
            assert any(value in i.options.get(name, []) for i in menu.items.values())
    for g in m.items:
        item = menu.items[g.menu_id]
        for opt, allowed in item.options.items():
            needs_choice = len(allowed) > 1 and opt not in menu.option_defs.get(opt, {}).get("default", "") \
                and "default" not in menu.option_defs.get(opt, {})
            if needs_choice:  # 반드시 골라야 하는 옵션은 미션이 정해 줘야 시범이 담기까지 갈 수 있다
                assert opt in g.options, f"{m.id}: {g.menu_id}의 {opt}를 미션에서 정해야 함"
    # 틀리게 하면(첫 음료 수량 +1) 실패하고 시범이 나온다
    wrong = [dict(c) for c in cart]
    wrong[0]["quantity"] += 1
    r = submit(client, start(client, m.id), wrong, m.dine_option, m.points, m.payment_method)
    assert not r["passed"] and r["demo"]["focus_step"] is not None
    # 시범의 적립·결제 단계가 미션 조건과 같다
    assert ("points:yes" in targets) == (m.points is True) and ("points:skip" in targets) == (m.points is not True)
    assert f"pay:{m.payment_method or 'card'}" in targets


def test_ai_sentence_quoting_script_falls_back(client, with_llm):
    async def quoting(*a):  # 시범 대본을 따옴표째 옮긴 답은 쓰지 않는다
        return {"action_id": "minus:americano.temp-ice", "what_wrong": "2잔이 담겼어요.",
                "how_fix": "'아래 장바구니를 열어요.' 다음으로 '−'를 눌러요."}

    with_llm(quoting)
    iv = tap(client, start(client), "add-to-cart", [{**ICE_AM, "quantity": 2}])
    assert iv["say"] == "아메리카노를 1잔 주문해야 하는데 2잔이 담겼어요. 바로잡는 방법을 보여 드릴게요."


# ---------- 영어 (?lang=en) ----------

HANGUL = re.compile(r"[가-힣]")


def test_english_menu_and_missions(client):
    menu = client.get("/menu?lang=en").json()
    assert menu["lang"] == "en" and menu["categories"][0] == "커피"  # 키는 그대로
    assert menu["category_labels"] == {"커피": "Coffee", "음료": "Drinks", "차": "Tea", "디저트": "Desserts"}
    for i in menu["items"]:
        assert not HANGUL.search(i["name"] + i["description"] + "".join(i["allergens"])), i["id"]
    for d in menu["option_defs"].values():
        assert not HANGUL.search(json.dumps([d["label"], d.get("question"), d["values"]], ensure_ascii=False))
    for m in client.get("/missions?lang=en").json()["missions"]:
        assert not HANGUL.search(m["title"] + m["instruction"] + json.dumps(m["goal"], ensure_ascii=False)), m["id"]
        steps = client.get(f"/missions/{m['id']}/demo?lang=en").json()["steps"]
        assert not any(HANGUL.search(s["say"]) for s in steps), m["id"]
    assert client.get("/menu").json()["lang"] == "ko"  # 기본은 한국어


def test_english_grading_hints_and_demo(client):
    en = "?lang=en"
    r = client.post(f"/practices/{start(client, 'm2')}/submit{en}", json={"cart": {"items": [HOT_AM]}}).json()
    assert r["message"] == "So close! Shall we watch the demo and try again?"
    assert [x["message"] for x in r["mistakes"]] == [
        "You chose Americano instead of Café Latte.", "You need 2 cups of Café Latte, but you added 1 cup."]
    pid = start(client)
    two = {"menu_id": "americano", "quantity": 2, "options": {"temp": "ice"}}
    iv = client.post(f"/practices/{pid}/events{en}", json={
        "target": "add-to-cart", "screen": "menu", "cart": {"items": [two]}}).json()["intervention"]
    assert iv["after_demo"] == "Now you try. Tap the '−' button next to Iced Americano once."
    assert iv["demo"]["steps"][-1]["say"] == "Tap '−' next to Iced Americano to take one away."
    body = {"screen": "menu", "cart": {"items": [two]}}
    texts = [client.post(f"/practices/{pid}/hints{en}", json=body).json()["text"] for _ in range(2)]
    assert texts == ["Check how many cups are in your cart.", "Tap the '−' button next to Iced Americano once."]
    steps = client.get(f"/missions/m19/demo{en}").json()["steps"]
    assert [s["say"] for s in steps][-2:] == ["Choose 'Mobile pay'.", "Tap 'Show barcode' to finish paying."]
    r = client.post(f"/practices/{start(client, 'm16')}/submit{en}", json={
        "cart": {"items": [{"menu_id": "madeleine", "quantity": 2}]}}).json()
    assert r["mistakes"][0]["message"] == "You need 1 piece of Madeleine, but you added 2 pieces."


def test_intervention_does_not_wait_for_ai_by_default(client, monkeypatch):
    """실수 직후 시범은 AI를 기다리지 않고 바로 나온다 (기본 설정)."""
    called = []

    async def slow(*a):
        called.append(1)
        raise AssertionError("AI를 부르면 안 됨")

    monkeypatch.setattr(llm, "_ask_llm", slow)
    app.dependency_overrides[get_settings] = lambda: Settings(ollama_base_url="http://fake",
                                                              database_url="sqlite:///./test.db")
    try:
        iv = tap(client, start(client), "add-to-cart", [{**ICE_AM, "quantity": 2}])
    finally:
        app.dependency_overrides.clear()
    assert not called and iv["source"] == "rule" and iv["ai_ok"]  # 일부러 안 쓴 것이라 'AI 연결 안내'도 없음


def test_intervention_ai_budget(client, with_llm):
    """AI를 켜도 정해진 시간 안에 답이 없으면 규칙 문장으로 바로 답한다."""
    import asyncio
    import time

    async def hang(*a):
        await asyncio.sleep(10)

    with_llm(hang)
    app.dependency_overrides[get_settings] = lambda: Settings(
        ollama_base_url="http://fake", database_url="sqlite:///./test.db", intervene_llm_timeout_seconds=0.3)
    t0 = time.monotonic()
    iv = tap(client, start(client), "add-to-cart", [{**ICE_AM, "quantity": 2}])
    assert time.monotonic() - t0 < 2 and iv["source"] == "rule"


# ---------- 음성 (TTS) ----------

from app.services import tts  # noqa: E402


def test_tts_normalizes_for_natural_speech():
    assert tts.normalize("차가운 아메리카노 옆 '−'를 눌러 한 잔을 빼요.", "ko") == "차가운 아메리카노 옆 빼기를 눌러 한 잔을 빼요."
    assert tts.normalize("'+'를 눌러 2잔으로 만들어요.", "ko") == "더하기를 눌러 두 잔으로 만들어요."
    assert tts.normalize("휴대폰 번호 8자리를 눌러요.", "ko") == "휴대폰 번호 여덟 자리를 눌러요."
    assert tts.normalize("주문번호는 127번입니다.", "ko") == "주문번호는 127번입니다."  # 큰 수는 그대로
    assert tts.normalize("Tap '−' next to Iced Americano. It isn't 'Remove'.", "en") == \
        "Tap minus next to Iced Americano. It isn't Remove."


def test_tts_endpoint_caches(client, monkeypatch):
    calls = []

    async def fake(settings, text, lang, voice):
        calls.append((text, lang, voice))
        return b"ID3-fake-mp3"

    monkeypatch.setattr(tts, "_synthesize", fake)
    tts._cache.clear()
    for _ in range(3):
        r = client.get("/tts", params={"text": "'결제하기'를 눌러요.", "lang": "ko"})
        assert r.status_code == 200 and r.content == b"ID3-fake-mp3"
        assert r.headers["content-type"] == "audio/mpeg" and "max-age" in r.headers["cache-control"]
    assert calls == [("결제하기를 눌러요.", "ko", "ko-KR-Chirp3-HD-Aoede")]  # 한 번만 합성
    client.get("/tts", params={"text": "Tap 'Pay now'.", "lang": "en"})
    assert calls[-1] == ("Tap Pay now.", "en", "en-US-Chirp3-HD-Aoede")
    assert client.get("/tts", params={"text": "가" * 301}).status_code == 422


def test_tts_failure_is_503(client, monkeypatch):
    async def boom(*a):
        raise RuntimeError("no credentials")

    monkeypatch.setattr(tts, "_synthesize", boom)
    tts._cache.clear()
    assert client.get("/tts", params={"text": "실패하는 문장"}).status_code == 503

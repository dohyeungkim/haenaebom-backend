"""학습자에게 보여 주고 읽어 줄 문장 (한국어 / 영어).

- 채점·시범·힌트 코드는 문장을 직접 쓰지 않고 여기서 가져온다. 언어마다 같은 이름의 메서드가 있다.
- 버튼 이름(따옴표 안)은 키오스크 화면(haenaebom)의 그 언어 글자와 같아야 한다.
- 수량 단위는 메뉴 데이터의 키('잔'·'개')로 받는다. 영어는 cup(s) / piece(s)로 읽는다.
"""

from typing import Literal

from app.services.text import count, josa, quoted

Lang = Literal["ko", "en"]
LANGS: tuple[Lang, ...] = ("ko", "en")


class Ko:
    lang: Lang = "ko"

    # ---------- 화면 버튼 이름 ----------
    DINE = {"dine_in": "매장에서 먹어요", "takeout": "포장해 가요"}
    DINE_CHIP = {"dine_in": "매장", "takeout": "포장"}  # 주문 확인 화면의 [매장 바꾸기] 버튼 글자
    POINTS = {True: "적립할게요", False: "적립 안 할게요"}
    PAY = {"card": "신용·체크카드", "qr": "간편결제"}
    PAY_SUBMIT = {"card": "카드 꽂기", "qr": "바코드 보여 주기"}  # 결제 방법을 고르면 나타나는 버튼
    NOT_CHOSEN = "선택 안 함"
    NOW = "이제 직접 "  # 시범 뒤 "이제 직접 …해 보세요" 앞머리

    def qty(self, n: int, unit: str) -> str:
        return f"{n}{unit}"

    def now(self, text: str) -> str:
        return self.NOW + text

    def opts(self, labels: list[str]) -> str:
        return ", ".join(labels)

    # ---------- 채점 ----------
    def wrong_option(self, name: str, want: str, got: str) -> str:
        return f"{josa(name, '은', '는')} {quoted(want, '을', '를')} 골라야 하는데 {quoted(got, '을', '를')} 고르셨어요."

    def wrong_quantity(self, name: str, want: int, got: int, unit: str, contrast: bool = False) -> str:
        subject = josa(name, "은", "는") if contrast else josa(name, "을", "를")
        return f"{subject} {want}{unit} 주문해야 하는데 {count(got, unit, '을', '를')} 담으셨어요."

    def wrong_menu(self, want: str, got: str) -> str:
        return f"{want} 대신 {josa(got, '을', '를')} 고르셨어요."

    def missing_item(self, name: str) -> str:
        return f"{josa(name, '을', '를')} 담지 않으셨어요."

    def extra_item(self, name: str) -> str:
        return f"미션에 없는 {josa(name, '을', '를')} 담으셨어요."

    def wrong_choice(self, want: str, got: str) -> str:
        return f"{quoted(want, '을', '를')} 골라야 하는데 {quoted(got, '을', '를')} 고르셨어요."

    def wrong_payment(self, want: str, got: str) -> str:
        return f"결제는 {quoted(want, '을', '를')} 골라야 하는데 {quoted(got, '을', '를')} 고르셨어요."

    def submit_message(self, passed: bool, first_try: bool, empty: bool) -> str:
        if passed:
            return "잘하셨어요! 미션 성공이에요." if first_try else "해내셨어요! 이번엔 성공이에요."
        if empty:
            return "아직 담은 음료가 없어요. 시범을 보고 다시 해 볼까요?"
        return "아쉬워요. 시범을 보고 다시 해 볼까요?"

    # ---------- 시범 단계 ----------
    def say_category(self, label: str) -> str:
        return f"'{label}' 메뉴를 눌러요."

    def say_menu(self, name: str) -> str:
        return f"{quoted(name, '을', '를')} 눌러요."

    def say_option(self, label: str) -> str:
        return f"{quoted(label, '을', '를')} 골라요."

    def say_qty(self, plus: bool, n: int, unit: str) -> str:
        return f"'{'+' if plus else '−'}'를 눌러 {count(n, unit, '으로', '로')} 만들어요."

    say_add = "'장바구니에 담기'를 눌러요."
    say_cart_check = "아래 장바구니를 눌러 담은 메뉴를 확인해요."
    say_checkout = "'주문하기'를 눌러요."
    say_submit = "'결제하기'를 눌러요."
    say_points_key = "휴대폰 번호 8자리를 눌러요. 연습이라 아무 번호나 괜찮아요."
    say_points_save = "번호를 다 누르면 '적립하기'를 눌러요."

    def say_press(self, label: str) -> str:
        return f"{quoted(label, '을', '를')} 눌러요."

    def say_pay_submit(self, label: str) -> str:
        return f"{quoted(label, '을', '를')} 눌러 결제를 마쳐요."

    def say_dine_any(self, label: str) -> str:
        return f"이번 미션은 어느 쪽이든 괜찮아요. {quoted(label, '을', '를')} 골라요."

    # ---------- 실시간 시범·힌트: 동작 ----------
    say_open_cart = "아래 장바구니를 열어요."

    def times(self, n: int) -> str:
        return "한 번" if n == 1 else f"{n}번"

    def say_line_qty(self, plus: bool, name: str, unit: str) -> str:
        if plus:
            return f"{name} 옆 '+'를 눌러 한 {josa(unit, '을', '를')} 더해요."
        return f"{name} 옆 '−'를 눌러 한 {josa(unit, '을', '를')} 빼요."

    def label_line_qty(self, plus: bool, name: str, times: int) -> str:
        return f"장바구니의 {name} 줄에서 '{'+' if plus else '−'}'를 {self.times(times)} 누르기"

    def do_line_qty(self, plus: bool, name: str, times: int) -> str:
        return f"{name} 옆 '{'+' if plus else '−'}' 버튼을 {self.times(times)} 눌러 보세요."

    def say_remove(self, name: str) -> str:
        return f"{name} 옆 '삭제'를 눌러요."

    def label_remove(self, name: str) -> str:
        return f"장바구니에서 {name} 줄 삭제하기"

    def do_remove(self, name: str) -> str:
        return f"{name} 옆 '삭제' 버튼을 눌러 보세요."

    def label_replace(self, name: str, goal: str, n: int, unit: str) -> str:
        return f"{name} 줄을 삭제하고 {goal} {count(n, unit, '을', '를')} 다시 담기"

    def do_replace(self, name: str) -> str:
        return f"먼저 {name} 옆 '삭제' 버튼을 누르고, 다시 골라 보세요."

    def label_add(self, goal: str, n: int, unit: str) -> str:
        return f"{goal} {n}{unit} 담기"

    def do_find_in_category(self, category: str, name: str) -> str:
        return f"'{category}' 메뉴를 누르고 {quoted(name, '을', '를')} 찾아 눌러 보세요."

    def do_find(self, name: str) -> str:
        return f"{quoted(name, '을', '를')} 찾아 눌러 보세요."

    def do_from_say(self, say: str) -> str:
        """시범 문장을 권유로: "'차갑게'를 골라요." → "'차갑게'를 골라 보세요." """
        return say.replace("요.", " 보세요.")

    def label_choose(self, label: str) -> str:
        return f"{label} 고르기"

    def label_press(self, label: str) -> str:
        return f"'{label}' 누르기"

    def do_dine_chip(self, now: str, want: str) -> str:
        return f"'{self.DINE_CHIP[now]} 바꾸기'를 눌러 {josa(self.DINE_CHIP[want], '으로', '로')} 바꿔 보세요."

    def do_press(self, label: str) -> str:
        return f"{quoted(label, '을', '를')} 눌러 보세요."

    do_submit = "이제 '결제하기' 버튼을 눌러 보세요."
    do_checkout = "담은 메뉴가 미션과 같아요. 이제 '주문하기' 버튼을 눌러 보세요."
    submit_btn = "결제하기"
    checkout_btn = "주문하기"

    # ---------- 실시간 시범·힌트: 문제 ----------
    def p_extra(self, name: str) -> str:
        return f"미션에 없는 {josa(name, '이', '가')} 담겼어요."

    clue_extra = "장바구니에 미션에 없는 메뉴가 있는지 확인해 보세요."

    def p_option(self, name: str, want: str, got: str) -> str:
        return f"{josa(name, '은', '는')} {quoted(want, '을', '를')} 골라야 하는데 {quoted(got, '으로', '로')} 담겼어요."

    def clue_option(self, option_label: str) -> str:
        return f"담은 메뉴의 {josa(option_label, '이', '가')} 미션과 같은지 확인해 보세요."

    def p_over(self, name: str, want: int, got: int, unit: str) -> str:
        return f"{josa(name, '을', '를')} {want}{unit} 주문해야 하는데 {count(got, unit, '이', '가')} 담겼어요."

    def clue_over(self, unit: str) -> str:
        return f"몇 {josa(unit, '이', '가')} 담겼는지 장바구니를 확인해 보세요."

    def p_under(self, name: str, want: int, got: int, unit: str) -> str:
        return f"{josa(name, '을', '를')} {want}{unit} 주문해야 하는데 {got}{unit}만 담겼어요."

    def clue_under(self, unit: str) -> str:
        return f"미션에서 몇 {josa(unit, '을', '를')} 주문해야 하는지 다시 읽어 보세요."

    def p_missing(self, goal: str) -> str:
        return f"아직 {josa(goal, '을', '를')} 담지 않았어요."

    clue_missing = "미션 문장을 다시 읽어 보세요. 어떤 메뉴가 필요할까요?"

    def p_dine(self, want: str) -> str:
        return f"{quoted(want, '을', '를')} 골라야 해요."

    clue_dine = "드시고 가시는지, 가져가시는지 미션을 다시 확인해 보세요."

    def rule_say(self, message: str) -> str:
        return f"{message} 바로잡는 방법을 보여 드릴게요."

    hint_demo = "제가 한 번 보여 드릴게요. 잘 보시고 따라 해 보세요."
    hint_no_problem = "담은 메뉴가 미션과 같다면 다음 단계로 넘어가 보세요."
    no_problem = "없음 (다음 단계로 가면 됨)"

    def goal_points(self, save: bool) -> str:
        return "포인트 적립하기" if save else "포인트 적립하지 않기"

    def goal_pay(self, label: str) -> str:
        return f"{label}로 결제하기"

    def price_note(self, price: int) -> str:
        return f" (+{price}원)"

    # ---------- AI 프롬프트 ----------
    TEACHER = """너는 키오스크가 처음인 어르신에게 카페 주문을 가르치는 친절한 선생님이다.
말투 규칙
- 존댓말, 쉬운 우리말. 영어·전문용어(옵션, 카트, 클릭, 터치 등) 대신 '고르기', '장바구니', '누르기'를 쓴다.
- 혼내거나 재촉하지 않는다. "괜찮아요", "천천히" 같은 말로 안심시켜도 좋다.
- 막연하게 말하지 않는다. 메뉴 이름, 차갑게/따뜻하게 같은 선택, 수량(음료는 '잔', 디저트는 '개'), 버튼 이름('−', '+', '삭제', '주문하기')을
  주어진 데이터 그대로 구체적으로 말한다.
- 버튼 위치는 steps 문장에 나온 표현('아래 장바구니', '음료 옆')만 쓴다. steps에 위치가 없으면 '화면 가운데', '오른쪽 위'
  같은 위치를 말하지 말고 버튼 이름만 말한다. 데이터에 없는 가격·할인·재료도 지어내지 않는다.
- steps 문장을 따옴표로 통째로 옮기지 말고 자연스러운 말로 풀어 쓴다. 따옴표는 버튼·메뉴 이름에만 쓴다.
"""

    INTERVENE = """
학습자가 방금 실수를 했다. 미리 정해진 시범 동작(candidates) 중 가장 쉽고 짧게 바로잡는 것 하나를 고르고,
시범을 시작하기 전에 들려줄 말을 두 문장으로 나눠 쓴다.
- action_id: candidates의 id 중 하나만 쓴다.
- what_wrong: 미션(goal)과 지금 장바구니(cart)가 무엇이 다른지 한 문장, 50자 이내. 메뉴 이름·선택·수량을 넣는다.
- how_fix: 고른 동작의 steps대로 어느 버튼을 몇 번 누르면 되는지 말하고, 지금 보여 드린다고 끝맺는 한 문장, 60자 이내.
예시
- {"action_id": "minus:americano.temp-ice", "what_wrong": "아메리카노는 1잔만 필요한데 지금 2잔이 담겨 있어요.",
   "how_fix": "장바구니에서 아메리카노 옆 '−'를 한 번 누르면 돼요. 제가 먼저 보여 드릴게요."}
- {"action_id": "replace:americano.temp-hot", "what_wrong": "미션은 차가운 아메리카노인데 따뜻한 것으로 담겼어요.",
   "how_fix": "'삭제'로 지우고 '차갑게'를 골라 다시 담으면 돼요. 함께 보실까요?"}
반드시 JSON 하나만 출력: {"action_id": "...", "what_wrong": "...", "how_fix": "..."}"""

    HINT1 = """
학습자가 첫 번째 힌트를 요청했다. 스스로 알아챌 수 있게 생각할 거리를 두 문장으로 준다.
정답 버튼 이름('−', '+', '삭제', '담기', '주문하기' 등)과 몇 번 누를지는 절대 말하지 않는다.
- check: 화면의 어디에서 무엇을 확인하면 되는지 한 문장, 50자 이내. (example 문장을 참고해 구체적으로)
- why: 미션(mission) 문장의 어떤 부분과 비교하면 되는지 한 문장, 50자 이내.
예시
- {"check": "아래 장바구니에 아메리카노가 몇 잔 담겼는지 세어 보세요.", "why": "미션에서는 아메리카노를 몇 잔 주문하라고 했는지 떠올려 보세요."}
반드시 JSON 하나만 출력: {"check": "...", "why": "..."}"""

    HINT2 = """
학습자가 두 번째 힌트를 요청했다. 이번에는 눌러야 할 버튼을 정확히 짚어 두 문장으로 안내한다.
내용은 next_action, steps와 같아야 하고 다른 버튼을 말하면 안 된다.
- where: 어떤 버튼을 찾으면 되는지 한 문장, 50자 이내. 위치는 steps에 나온 표현만 쓰고, 없으면 버튼 이름만 말한다.
- how: 그 버튼을 몇 번 누르고, 누르면 무엇이 어떻게 바뀌는지 한 문장, 60자 이내.
예시
- {"where": "장바구니의 차가운 아메리카노 옆에 '−' 버튼이 있어요.", "how": "그 버튼을 한 번 누르면 2잔이 1잔으로 줄어들어요."}
- {"where": "화면에서 '포장해 가요'라고 쓰인 버튼을 찾아보세요.", "how": "그 버튼을 한 번 누르면 가져가실 수 있게 포장으로 바뀌어요."}
반드시 JSON 하나만 출력: {"where": "...", "how": "..."}"""

    ASK = """
학습자가 연습 중에 질문을 했다. 지금 상황(mission, cart, problem, next_action, steps)과 메뉴 데이터(menu)만 근거로 답한다.
- answer: 두세 문장, 150자 이내.
  1) 질문에 먼저 바로 답한다. 메뉴 질문이면 질문한 그 메뉴만 menu의 설명·카페인·알레르기·고를 수 있는 선택·추가 금액으로
     알려 준다. 질문하지 않은 다른 메뉴는 말하지 않는다.
  2) 이어서 지금 해야 할 다음 행동(next_action)을 짧게 안내한다.
- 적립·결제는 mission의 goal에 적힌 것만 말한다. 할인·쿠폰·영업시간처럼 menu와 상황 데이터에 없는 질문은 "있다/없다"를 단정하지 말고
  반드시 "그건 여기서는 알 수 없어요."로 시작한 뒤 다음 행동만 안내한다.
예시
- {"answer": "빼기 버튼은 장바구니의 음료 이름 옆에 있는 '−' 버튼이에요. 차가운 아메리카노 옆 '−'를 한 번 눌러 1잔으로 맞춰 보세요."}
- {"answer": "그건 여기서는 알 수 없어요. 지금은 '커피' 메뉴에서 아메리카노를 눌러 '차갑게'를 골라 보세요."}
반드시 JSON 하나만 출력: {"answer": "..."}"""

    LIMIT = 1.0  # AI 문장 길이 제한 배율 (영어는 같은 말이 더 길다)


class En(Ko):
    lang: Lang = "en"

    DINE = {"dine_in": "Eat here", "takeout": "Take out"}
    DINE_CHIP = {"dine_in": "Eat here", "takeout": "Take out"}
    POINTS = {True: "Yes, save points", False: "No, thanks"}
    PAY = {"card": "Credit/Debit card", "qr": "Mobile pay"}
    PAY_SUBMIT = {"card": "Insert card", "qr": "Show barcode"}
    NOT_CHOSEN = "Not chosen"
    NOW = "Now you try. "
    UNITS = {"잔": ("cup", "cups"), "개": ("piece", "pieces")}

    def unit_word(self, unit: str, n: int = 2) -> str:
        one, many = self.UNITS.get(unit, ("", ""))
        return one if n == 1 else many

    def qty(self, n: int, unit: str) -> str:
        return f"{n} {self.unit_word(unit, n)}".strip()

    def _of(self, n: int, unit: str, name: str) -> str:
        return f"{self.qty(n, unit)} of {name}"

    def opts(self, labels: list[str]) -> str:
        return ", ".join(labels)

    # ---------- 채점 ----------
    def wrong_option(self, name, want, got):
        return f"{name} should be '{want}', but you chose '{got}'."

    def wrong_quantity(self, name, want, got, unit, contrast=False):
        return f"You need {self._of(want, unit, name)}, but you added {self.qty(got, unit)}."

    def wrong_menu(self, want, got):
        return f"You chose {got} instead of {want}."

    def missing_item(self, name):
        return f"You didn't add {name}."

    def extra_item(self, name):
        return f"You added {name}, which isn't part of the mission."

    def wrong_choice(self, want, got):
        return f"You needed to choose '{want}', but you chose '{got}'."

    def wrong_payment(self, want, got):
        return f"For payment, you needed to choose '{want}', but you chose '{got}'."

    def submit_message(self, passed, first_try, empty):
        if passed:
            return "Well done! Mission complete." if first_try else "You did it! You got it this time."
        if empty:
            return "You haven't added anything yet. Shall we watch the demo and try again?"
        return "So close! Shall we watch the demo and try again?"

    # ---------- 시범 단계 ----------
    def say_category(self, label):
        return f"Tap the '{label}' tab."

    def say_menu(self, name):
        return f"Tap '{name}'."

    def say_option(self, label):
        return f"Choose '{label}'."

    def say_qty(self, plus, n, unit):
        return f"Tap '{'+' if plus else '−'}' to make it {self.qty(n, unit)}."

    say_add = "Tap 'Add to cart'."
    say_cart_check = "Tap the cart below to check what you added."
    say_checkout = "Tap 'Order'."
    say_submit = "Tap 'Pay now'."
    say_points_key = "Enter the 8 digits of your phone number. For practice, any number is fine."
    say_points_save = "When the number is in, tap 'Save points'."

    def say_press(self, label):
        return f"Tap '{label}'."

    def say_pay_submit(self, label):
        return f"Tap '{label}' to finish paying."

    def say_dine_any(self, label):
        return f"Either one is fine for this mission. Choose '{label}'."

    # ---------- 동작 ----------
    say_open_cart = "Open the cart below."

    def times(self, n):
        return {1: "once", 2: "twice"}.get(n, f"{n} times")

    def say_line_qty(self, plus, name, unit):
        if plus:
            return f"Tap '+' next to {name} to add one more."
        return f"Tap '−' next to {name} to take one away."

    def label_line_qty(self, plus, name, times):
        return f"Tap '{'+' if plus else '−'}' on the {name} line in the cart {self.times(times)}"

    def do_line_qty(self, plus, name, times):
        return f"Tap the '{'+' if plus else '−'}' button next to {name} {self.times(times)}."

    def say_remove(self, name):
        return f"Tap 'Remove' next to {name}."

    def label_remove(self, name):
        return f"Remove the {name} line from the cart"

    def do_remove(self, name):
        return f"Tap the 'Remove' button next to {name}."

    def label_replace(self, name, goal, n, unit):
        return f"Remove the {name} line and add {self._of(n, unit, goal)} again"

    def do_replace(self, name):
        return f"First tap 'Remove' next to {name}, then choose again."

    def label_add(self, goal, n, unit):
        return f"Add {self._of(n, unit, goal)}"

    def do_find_in_category(self, category, name):
        return f"Tap the '{category}' tab, then find and tap '{name}'."

    def do_find(self, name):
        return f"Find and tap '{name}'."

    def do_from_say(self, say):
        return say

    def label_choose(self, label):
        return f"Choose {label}"

    def label_press(self, label):
        return f"Tap '{label}'"

    def do_dine_chip(self, now, want):
        return f"Tap 'Change' next to '{self.DINE_CHIP[now]}' to switch to '{self.DINE[want]}'."

    def do_press(self, label):
        return f"Tap '{label}'."

    do_submit = "Now tap the 'Pay now' button."
    do_checkout = "Your cart matches the mission. Now tap the 'Order' button."
    submit_btn = "Pay now"
    checkout_btn = "Order"

    # ---------- 문제 ----------
    def p_extra(self, name):
        return f"{name} is in your cart, but it isn't part of the mission."

    clue_extra = "Check whether your cart has anything that isn't in the mission."

    def p_option(self, name, want, got):
        return f"{name} should be '{want}', but it was added as '{got}'."

    def clue_option(self, option_label):
        return f"Check whether the {option_label.lower()} of what you added matches the mission."

    def _is(self, n):
        return "is" if n == 1 else "are"

    def p_over(self, name, want, got, unit):
        return f"You need {self._of(want, unit, name)}, but {self.qty(got, unit)} {self._is(got)} in your cart."

    def clue_over(self, unit):
        return f"Check how many {self.unit_word(unit)} are in your cart."

    def p_under(self, name, want, got, unit):
        return f"You need {self._of(want, unit, name)}, but only {self.qty(got, unit)} {self._is(got)} in your cart."

    def clue_under(self, unit):
        return f"Read the mission again. How many {self.unit_word(unit)} should you order?"

    def p_missing(self, goal):
        return f"You haven't added {goal} yet."

    clue_missing = "Read the mission again. Which item do you need?"

    def p_dine(self, want):
        return f"You need to choose '{want}'."

    clue_dine = "Check the mission again: are you eating here or taking it out?"

    def rule_say(self, message):
        return f"{message} Let me show you how to fix it."

    hint_demo = "Let me show you once. Watch closely, then try it yourself."
    hint_no_problem = "If your cart matches the mission, go on to the next step."
    no_problem = "none (go on to the next step)"

    def goal_points(self, save):
        return "Save points" if save else "Don't save points"

    def goal_pay(self, label):
        return f"Pay with {label}"

    def price_note(self, price):
        return f" (+₩{price:,})"

    TEACHER = """You are a kind teacher showing an older adult, who has never used a kiosk, how to order at a café.
Speaking rules
- Warm, polite, plain English. Use everyday words: say 'choose', 'cart', 'tap' instead of jargon like 'option', 'click', 'UI'.
- Never scold or rush. Reassuring words like "That's okay" or "Take your time" are welcome.
- Be specific. Use the item names, choices such as hot/iced, quantities (drinks in cups, desserts in pieces),
  and button names ('−', '+', 'Remove', 'Order') exactly as given in the data.
- Only describe button positions with words that appear in the steps ('the cart below', 'next to the drink'). If the steps
  give no position, don't invent one like 'in the middle' or 'top right'; just name the button. Never invent prices,
  discounts or ingredients that aren't in the data.
- Don't copy a steps sentence inside quotes; say it naturally. Use quotes only for button and item names.
- Answer in English only.
"""

    INTERVENE = """
The learner just made a mistake. Pick the single easiest, shortest fix from the predefined demo actions (candidates),
and write what to say before the demo, split into two sentences.
- action_id: exactly one id from candidates.
- what_wrong: one sentence, at most 110 characters, saying how the cart differs from the mission goal. Include the item name, choice and quantity.
- how_fix: one sentence, at most 130 characters, saying which button to tap and how many times (following the chosen action's steps), ending by saying you'll show them now.
Examples
- {"action_id": "minus:americano.temp-ice", "what_wrong": "You only need 1 Americano, but there are 2 in your cart.",
   "how_fix": "Just tap '−' next to Americano in the cart once. Let me show you first."}
- {"action_id": "replace:americano.temp-hot", "what_wrong": "The mission asks for an iced Americano, but a hot one was added.",
   "how_fix": "Remove it with 'Remove', then choose 'Iced' and add it again. Let's watch together."}
Output exactly one JSON object: {"action_id": "...", "what_wrong": "...", "how_fix": "..."}"""

    HINT1 = """
The learner asked for a first hint. Give them something to think about in two sentences so they can notice the problem themselves.
Never say the answer's button name ('−', '+', 'Remove', 'Add', 'Order', etc.) or how many times to tap it.
- check: one sentence, at most 110 characters: what to check, and where on the screen. (Use the example sentence as a guide.)
- why: one sentence, at most 110 characters: which part of the mission sentence to compare it with.
Example
- {"check": "Count how many Americanos are in the cart below.", "why": "Think back to how many Americanos the mission asked for."}
Output exactly one JSON object: {"check": "...", "why": "..."}"""

    HINT2 = """
The learner asked for a second hint. This time point out exactly which button to tap, in two sentences.
It must match next_action and steps; never mention a different button.
- where: one sentence, at most 110 characters: which button to look for. Only use position words from the steps; otherwise just name the button.
- how: one sentence, at most 130 characters: how many times to tap it and what will change.
Examples
- {"where": "There's a '−' button next to the iced Americano in the cart.", "how": "Tap it once and 2 cups will become 1."}
- {"where": "Look for the button that says 'Take out'.", "how": "Tap it once and your order will be packed to go."}
Output exactly one JSON object: {"where": "...", "how": "..."}"""

    ASK = """
The learner asked a question during practice. Answer using only the current situation (mission, cart, problem, next_action, steps) and the menu data (menu).
- answer: two or three sentences, at most 320 characters.
  1) First answer the question directly. For a menu question, describe only the item asked about, using its description, caffeine,
     allergens, available choices and extra prices from menu. Don't talk about other items.
  2) Then briefly say what to do next (next_action).
- About points and payment, only say what the mission goal says. For questions the data can't answer (discounts, coupons, opening hours),
  don't claim anything either way: start with "I'm afraid I can't tell from here." and then just give the next step.
Examples
- {"answer": "The minus button is the '−' next to each drink in the cart. Tap '−' next to the iced Americano once to make it 1 cup."}
- {"answer": "I'm afraid I can't tell from here. For now, tap Americano in the 'Coffee' tab and choose 'Iced'."}
Output exactly one JSON object: {"answer": "..."}"""

    LIMIT = 2.2


TEXTS: dict[str, Ko] = {"ko": Ko(), "en": En()}


def texts(lang: str) -> Ko:
    return TEXTS.get(lang, TEXTS["ko"])

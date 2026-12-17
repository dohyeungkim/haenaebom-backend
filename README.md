# 해내봄 교육용 키오스크 API (v2)

노약자가 카페 키오스크 주문을 **연습**하는 교육 서비스의 백엔드(FastAPI)입니다. 실제 주문과 결제는 하지 않습니다.

| 기능 | 요구사항 | API |
|---|---|---|
| 미션(연습 과제)과 전체 시범 | F-02, 협의 5 | `GET /missions`, `GET /missions/{id}`, `GET /missions/{id}/demo` |
| 연습 시작 / 요약 | | `POST /practices`, `GET /practices/{id}` |
| 조작 기록 + 실수하면 바로 시범 | **F-01** | `POST /practices/{id}/events` |
| 단계별 힌트, 말로 물어보기 | **F-03** | `POST /practices/{id}/hints` |
| 채점, 틀리면 전체 시범, 다시 도전, 연습 주문번호 | F-02, UR-03 | `POST /practices/{id}/submit` |
| 메뉴 | | `GET /menu` |
| AI 서버 깨우기 | | `POST /ai/warmup` |

- API: https://cafe-api-990788092168.asia-northeast3.run.app (문서 `/docs`)
- AI: Ollama `gemma4:e2b`(Cloud Run CPU, 서울, 비공개). 시범 동작 선택과 힌트 문장에만 쓰고, 실패하면 규칙 기반 기본 안내로 대체합니다.

## 연습 흐름

```
POST /practices {"mission_id":"m1","assist":true}          → practice_id
  ├─ 버튼을 누를 때마다  POST /practices/{id}/events         → 실수면 intervention(시범 하나)
  ├─ [힌트]             POST /practices/{id}/hints           → 1 생각할 거리 → 2 버튼 짚기 → 3 시범
  └─ 주문 마치기(결제)    POST /practices/{id}/submit          → 성공: 연습 주문번호 / 실패: 틀린 점 + 전체 시범 → 다시 도전
```

### 1. 실수하면 바로 시범 (F-01)

키오스크는 `data-demo`가 붙은 버튼을 누를 때마다, **누른 뒤의** 화면·장바구니를 보냅니다.

```json
POST /practices/{id}/events
{"type": "tap", "target": "add-to-cart", "screen": "menu",
 "cart": {"items": [{"menu_id": "americano", "quantity": 2, "options": {"temp": "ice"}}], "dine_option": null}}
```

```json
{"intervention": {
  "mistake": {"type": "over_quantity", "menu_id": "americano", "message": "아메리카노를 1잔 주문해야 하는데 2잔이 담겼어요."},
  "action_id": "minus:americano.temp-ice",
  "say": "한 잔만 필요하니 마이너스 버튼을 눌러볼게요.",
  "demo": {"focus_step": 1, "steps": [
    {"screen": "cart", "action": "tap", "target": "cart:open", "say": "아래 장바구니를 열어요."},
    {"screen": "cart", "action": "tap", "target": "cart:minus:americano.temp-ice", "say": "차가운 아메리카노 옆 '−'를 눌러 한 잔을 빼요."}]},
  "after_demo": "이제 직접 차가운 아메리카노 옆 '−' 버튼을 한 번 눌러 보세요.",
  "expected_target": "cart:minus:americano.temp-ice",
  "restore": true, "source": "ollama", "ai_ok": true}}
```

키오스크가 할 일은 다음 순서입니다.
1. `say`를 보여 줍니다.
2. 샌드박스에서 `demo`를 재생합니다.
3. **시범 직전 상태로 복원**합니다.
4. `after_demo`를 보여 줍니다.
5. 학습자가 `expected_target`을 누를 때까지 그 버튼을 강조합니다.

- **판단은 코드가 합니다.** 장바구니를 미션 목표와 비교해서 문제를 찾고, 문제마다 **미리 정의된 시범 동작 후보**를 만듭니다. 후보 예시는 `−` n번, 줄 삭제, 삭제 후 다시 담기, `+` n번, 빠진 음료 담기입니다.
- **AI는 후보 중 하나를 고르고 `say`를 다듬습니다.** 후보 목록은 JSON 스키마의 enum으로 강제합니다. 목록 밖의 답이 오거나, 응답이 늦거나, 실패하면 규칙 결과(첫 후보)를 씁니다(`source: "rule"`, `ai_ok: false`).
- **개입 시점**
  - 담기, 장바구니 `+`/`−`/삭제 직후: 지금 틀린 상태일 때만 개입합니다(미션에 없는 음료, 옵션 틀림, 수량 초과).
  - `cart:checkout`(주문하기)을 누를 때: 덜 담은 것(빠진 음료, 수량 부족)도 개입합니다.
- 같은 실수를 고치지 않고 계속 누르면 같은 시범을 되풀이하지 않습니다.
- `assist: false`(혼자 해 보기)이거나 이미 성공한 연습은 개입하지 않습니다.

### 2. 단계별 힌트 (F-03)

```json
POST /practices/{id}/hints
{"screen": "menu", "cart": {"items": [...]}, "context": {"category": "커피", "open_menu_id": null}}
```

| 같은 상황에서 | 예시 (1잔 미션에 2잔 담음) | 화면 |
|---|---|---|
| 1번째 | "몇 잔이 담겼는지 장바구니를 확인해 보세요." | 글자만 |
| 2번째 | "차가운 아메리카노 옆 '−' 버튼을 한 번 눌러 보세요." | `highlight_target` 강조 |
| 3번째 이후 | "제가 한 번 보여 드릴게요." | `demo` 재생 |

- **같은 상황**은 화면, 장바구니, 포장 여부, 열린 상세 시트로 판단합니다. 하나라도 바뀌면 다시 1단계부터 시작합니다.
- 1·2단계 문장은 AI가 만듭니다. 1단계는 정답 버튼을 말하지 않도록 지시합니다. 실패하면 고정 문구를 씁니다.
- `context.open_menu_id`, `sheet_options`, `sheet_quantity`를 보내면 상세 시트 안의 다음 행동(옵션, 수량, 담기)까지 짚어 줍니다.
- `question`("빼기 버튼이 어디 있어요?")을 보내면 `kind: "answer"`로 지금 상황에 맞춰 답하고, 다음에 누를 버튼을 강조합니다. 질문은 힌트 단계를 올리지 않습니다.

### 3. 채점과 다시 도전

`POST /practices/{id}/submit {"cart": {...}, "elapsed_seconds": 35, "points_saved": false, "payment_method": "card"}`

`points_saved`(적립했으면 true, 건너뛰었으면 false)와 `payment_method`(`card`/`qr`)는 미션 `goal.points`, `goal.payment_method`에 조건이 있을 때 채점합니다. 적립하지 않아야 하는 미션은 `points_saved`가 true일 때만 틀립니다.

- **성공**: `practice_order_number`(예: `"127"`)를 줍니다. 화면이나 Unity 카페에 "주문번호 127번"으로 보여 주면 됩니다. `summary`(도전 횟수, 힌트 사용, 시범 횟수, 걸린 시간)와 `next_mission_id`도 함께 줍니다.
- **실패**: 틀린 점(`mistakes`)과 처음부터 끝까지의 정답 시범(`demo`)을 줍니다. 시범에서는 틀린 단계를 `focus_step`으로 표시합니다. 같은 `practice_id`로 다시 도전합니다.

| 실수 | 문장 예시 |
|---|---|
| `wrong_menu` | 아메리카노 대신 카페라떼를 고르셨어요. (잔 수도 다르면 `wrong_quantity`가 하나 더 옵니다) |
| `wrong_quantity` | 아메리카노를 1잔 주문해야 하는데 2잔을 담으셨어요. |
| `wrong_option` | 아메리카노는 '차갑게'를 골라야 하는데 '따뜻하게'를 고르셨어요. (잔 수도 다르면 `wrong_quantity`가 하나 더 옵니다) |
| `missing_item` / `extra_item` | 딸기라떼를 담지 않으셨어요. / 미션에 없는 레몬에이드를 담으셨어요. |
| `wrong_dine_option` | '포장해 가요'를 골라야 하는데 '매장에서 먹어요'를 고르셨어요. |
| `wrong_points` | '적립할게요'를 골라야 하는데 '적립 안 할게요'를 고르셨어요. |
| `wrong_payment` | 결제는 '간편결제'를 골라야 하는데 '신용·체크카드'를 고르셨어요. |

수량 문장은 메뉴의 `unit`을 씁니다. 음료는 '잔', 디저트는 '개'입니다(예: 마들렌을 1개 주문해야 하는데 2개를 담으셨어요).

## 시범 target 이름 (`data-demo`)

`category:<카테고리>`, `menu:<menu_id>`, `option:<옵션>:<값>`, `qty:plus`, `qty:minus`, `add-to-cart`, `cart:open`, `cart:checkout`, `cart:minus:<줄>`, `cart:plus:<줄>`, `cart:remove:<줄>`, `confirm:submit`, `dine:<dine_in|takeout>`, `points:yes`, `points:key:<숫자>`, `points:save`, `points:skip`, `pay:<card|qr>`, `pay:submit`

전체 시범은 앱의 흐름 그대로 **매장/포장 → 메뉴 → 주문 확인 → 적립 → 결제** 순서입니다. 매장/포장·적립·결제 방법은 미션 조건을 따르고, 조건이 없으면 '매장에서 먹어요', '적립 안 할게요', '신용·체크카드' → '카드 꽂기'로 합니다. 적립해야 하는 미션은 '적립할게요' → 번호 누르기(`points:key:1`) → '적립하기'(`points:save`), 간편결제는 '간편결제' → '바코드 보여 주기'입니다. 시범 문장의 버튼 이름은 키오스크 화면(haenaebom `OrderScreens.tsx`)과 같아야 합니다. 단계의 `screen`은 `dine`, `menu`, `option`, `cart`, `confirm`, `points`, `pay` 중 하나입니다.

**줄 이름** = `menu_id` 뒤에 옵션을 이름순으로 `.<옵션>-<값>`처럼 이어 붙인 것입니다. 옵션은 장바구니 줄에 들어 있는 그대로 씁니다. 예: `americano.temp-ice`, `vanilla_latte.sweetness-less.temp-ice`

## 데이터

- [app/data/menu.json](app/data/menu.json): 연습 메뉴(음료 8종 + 디저트 4종). 옵션은 온도·단맛·크기·커피 진하기·우유·시럽·데우기·꿀이고, 옵션 값의 `price`는 추가 금액(원), 메뉴의 `unit`은 세는 단위입니다. 값이 하나뿐인 옵션은 자동으로 고르고, `default`가 있는 옵션은 묻지 않습니다. id·이름·값은 키오스크(haenaebom)와 같아야 합니다.
- [app/data/missions.json](app/data/missions.json): 미션 26개(레벨 1: 6개, 2: 7개, 3: 7개, 4: 3개, 5: 3개, 파일 순서 = 다음 미션 순서). 적립(`goal.points`)·결제 방법(`goal.payment_method`) 조건은 있을 때만 적습니다. `goal.items[].options`에는 꼭 맞춰야 하는 옵션만 적고, 온도처럼 반드시 골라야 하는 옵션은 미션 문장에도 넣습니다. 서버가 시작할 때 메뉴와 맞는지 검사하고, `tests/test_practice.py`가 모든 미션의 정답 통과·시범·오답 처리를 자동으로 검사합니다.
- DB(Cloud SQL): `practices`, `practice_events`(조작 기록), `practice_attempts`. 학습자 계정이나 장기 학습 이력은 두지 않습니다(요구사항 6.2).

## AI 모델 (CPU)

CPU 8개 서버에서 실제 힌트·시범 요청 7가지로 비교했습니다(모델을 불러온 뒤 기준).

| 모델 | 응답 시간 중앙값 | 최대 |
|---|---|---|
| **gemma4:e2b (운영)** | **3.2초** | 5.6초 |
| gemma4:e4b | 6.9초 | 16.3초 |
| qwen3:4b | 7.9초 | 29.9초 |

품질은 세 모델이 비슷했고 가장 빠른 e2b를 골랐습니다. Gemma 4는 Apache 2.0 라이선스입니다. 이전에 쓰던 GPU(L4) 서비스는 비용 때문에 삭제했습니다.

## 환경 변수

| 변수 | 설명 |
|---|---|
| `DATABASE_URL` | 직접 지정할 때 사용합니다. 없으면 로컬 SQLite `local.db` |
| `INSTANCE_CONNECTION_NAME`, `DB_USER`, `DB_PASS`, `DB_NAME` | Cloud Run에서 Cloud SQL 소켓으로 접속할 때 |
| `ALLOWED_ORIGINS` | CORS 허용 주소, 쉼표로 구분 |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | 예: `http://localhost:11434`, `gemma4:e2b`. 없으면 규칙 기반만 사용 |
| `OLLAMA_AUTH` | `google`이면 Cloud Run 비공개 서비스용 ID 토큰을 붙입니다 |
| `LLM_TIMEOUT_SECONDS` | 기본 15초. 넘으면 기본 안내로 대체 (CPU에서 두세 문장 생성에 4~10초) |

## 실행

```bash
uv sync
uv run uvicorn app.main:app --reload --port 8000     # http://localhost:8000/docs
uv run pytest                                        # 테스트 17개
```

## GCP (프로젝트 `virtual-cafe-kiosk-2612`)

| 리소스 | 리전 | 내용 |
|---|---|---|
| Cloud Run `cafe-api` | 서울 | 이 API |
| Cloud Run `cafe-kiosk` | 서울 | 키오스크 React 앱 |
| Cloud Run `ollama-cpu` | 서울 | CPU 8개·메모리 16GiB, 비공개. 요청 기반 과금, 최소 0대·최대 1대라 쓰지 않으면 비용 0. 깨어나는 데 약 20초, 그동안은 기본 안내로 대체. 이미지: [deploy/ollama-cpu](deploy/ollama-cpu) |
| Cloud SQL `cafe-db` | 서울 | PostgreSQL 16 |

```bash
gcloud run deploy cafe-api --source . --region asia-northeast3 --project virtual-cafe-kiosk-2612
```

v1의 실제 주문용 테이블(`orders`, `order_items`, `menu_state`, `staff_calls`, `learning_sessions`, `touch_events`, `guidance_logs`, `mission_attempts`)은 Cloud SQL에 남아 있지만 v2에서는 쓰지 않습니다.

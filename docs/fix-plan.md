# legacy-v1 버그 수정 계획

- 작성일: 2026-12-02
- 기준 문서: [bug-report.md](bug-report.md) (B01~B15), [baseline-test-report.md](baseline-test-report.md), [codebase-analysis.md](codebase-analysis.md)
- 상태: **승인됨, 적용 완료 (2026-12-02)**. D1~D9 기본값으로 적용. 단, D7(Vitest)·파일 분리 대신 기존 Playwright 테스트를 사용했고, 단계 10(DB 제약 적용)은 D8에 따라 SQL 파일만 작성한 채 별도 승인 대기.
- 대상 파일: `backend/main.py`, `backend/test_main.py`, `frontend/src.jsx`, `frontend/package.json`, `supabase/schema.sql` (+ 신규 마이그레이션 파일)

---

## 0. 착수 전 결정이 필요한 사항

아래 항목은 계약에 영향을 줍니다. 승인할 때 함께 확인해 주세요. 괄호 안은 이 계획이 가정한 기본값입니다.

| # | 결정 사항 | 제안 기본값 | 영향 버그 |
|---|---|---|---|
| D1 | 제목 최대 길이 | **200자** (trim 후 기준) | B05 |
| D2 | DELETE 성공 응답 | 기존 **`200 {"ok": true}` 유지** (DAY1 계약 문서가 없어 바꾸지 않음) | B09 |
| D3 | 오류 응답 형식 | FastAPI 기본 **`{"detail": string \| ValidationError[]}` 유지**. 새 형식(`{code, message}`)은 도입하지 않음 | B06, B08 |
| D4 | DB 연결 실패 시 상태 코드 | **`503`** + `{"detail": "Database unavailable"}`. 그 밖의 처리되지 않은 예외는 `500` + `{"detail": "Internal Server Error"}` (JSON) | B06, B13 |
| D5 | 알 수 없는 필드 | **`422`로 거부** (`extra="forbid"`). 현재 Frontend는 `title`, `completed`만 보내므로 영향 없음. 외부 클라이언트가 있다면 "무시 유지"로 바꿔야 함 | B10 |
| D6 | `completed` 타입 | **boolean만 허용** (`StrictBool`). `"yes"`, `1` → `422` | B10 |
| D7 | Frontend 테스트 도구 추가 | `vitest`, `@testing-library/react`, `jsdom`을 **devDependencies로 추가** | B03, B07, B11 |
| D8 | DB 제약 추가 | 테스트용 Supabase 프로젝트를 확보한 뒤, **별도 승인을 받고** 마이그레이션 적용. 확보 전에는 SQL 파일만 작성 | B05 |
| D9 | 백업 방식 | 현재 git 저장소가 아니므로 수정 전 `git init` 후 기준 커밋(또는 폴더 복사본) 생성 | 전체 |

---

## 1. 기존 API 계약 유지 원칙

DAY1 계약 문서가 저장소에 없으므로, **현재 정상 경로에서 관찰되는 동작을 계약으로 간주**하고 아래 범위를 넘는 변경은 하지 않습니다.

### 1.1 그대로 유지하는 것

| 항목 | 현재 계약 | 유지 방법 |
|---|---|---|
| 경로·메서드 | `GET/POST /api/todos`, `PATCH/DELETE /api/todos/{key}` | 경로, 메서드, 경로 변수 이름(`key`), UUID 형식 검증을 바꾸지 않음 |
| `GET` 성공 | `200`, `Todo[]` (`created_at` 오름차순) | 정렬 기준 유지. 동률일 때만 `id` 보조 정렬 추가 (B15) |
| `POST` 성공 | `201`, `Todo` 한 건, `completed=false` | 상태 코드·모양 유지 |
| `PATCH` 성공 | `200`, 수정된 `Todo` 한 건 | 유지 |
| `DELETE` 성공 | `200 {"ok": true}` | 유지 (D2) |
| `Todo` 필드 | `id`, `title`, `completed`, `created_at` | `response_model`로 이 4개 필드만 명시. **`created_at`은 `str`로 선언**해 DB가 준 문자열을 그대로 내보냄 (`datetime`으로 선언하면 Pydantic이 `+00:00`을 `Z`로 바꿔 직렬화 형식이 달라짐) |
| 요청 필드 | POST `{title}`, PATCH `{title?, completed?}` | 필드 이름·선택 여부 유지 |
| 빈 PATCH | `422 {"detail": "Empty patch"}` | 메시지까지 유지 |
| 없는 id DELETE | `404 {"detail": "Not Found"}` | 유지 |
| 오류 본문 키 | 항상 `detail` | 유지 (D3) |

### 1.2 의도적으로 바꾸는 것 (버그 수정에 해당)

| 변경 | 이전 | 이후 | 근거 |
|---|---|---|---|
| 빈·공백 제목 | `201` / `200` | `422` (Pydantic 검증 오류 배열) | B01, B04. 기존 테스트가 기대하는 동작 |
| 제목 앞뒤 공백 | 그대로 저장 | trim 후 저장 | B05 |
| 200자 초과 제목 | 저장 | `422` | B05, D1 |
| 없는 id PATCH | `200 {"ok": true}` | `404 {"detail": "Not Found"}` (DELETE와 동일) | B02. 기존 테스트가 기대하는 동작 |
| PATCH `{"title": null}` | `422 "Empty patch"` | `422` 검증 오류 (`title`은 null 불가) | B08 |
| `completed: "yes"` / `1` | `200` | `422` | B10, D6 |
| 알 수 없는 필드 | 무시 | `422` | B10, D5 |
| DB 오류 | 평문 `500`, CORS 헤더 없음 | JSON `503`/`500`, CORS 헤더 포함 | B06, B13 |

### 1.3 계약 보호 장치

- 변경 전후의 `/openapi.json`을 저장해 비교합니다. 경로·메서드·요청 스키마가 위 표 외에는 달라지지 않았는지 확인합니다.
- 1.1의 각 항목을 **계약 테스트**로 작성해 회귀 테스트에 포함합니다 (§5).
- 수정 완료 후 이 표를 `docs/api-contract.md`로 정리하는 것을 제안합니다 (선택).

---

## 2. 버그별 수정 계획

표기: **직접 영향**은 수정한 코드가 바로 바꾸는 동작이고, **간접 영향**은 그 변화가 다른 경로·버그·클라이언트에 미치는 영향입니다.

### 2.0 준비 작업: 테스트 기반 (모든 수정의 전제)

| 항목 | 내용 |
|---|---|
| 대상 파일 | `backend/test_main.py` (신규 `backend/conftest.py` 가능), `frontend/package.json`, `frontend/src.jsx` → 분리 |
| Backend | `FakeTable`을 메모리 저장소로 확장: `select`, `order`(복수 호출), `insert`, `update`, `delete`, `eq`, `execute` 지원. 오류 주입 옵션(`raise_on_execute=httpx.ConnectError(...)`, `empty_insert=True`) 추가. `dependency_overrides`는 모듈 전역이 아니라 **fixture에서 설정·해제** |
| Frontend | D7 승인 시 Vitest + React Testing Library + jsdom 도입, `"test": "vitest run"` 스크립트 추가. 테스트를 위해 `src.jsx`를 `App.jsx`(컴포넌트), `api.js`(요청 함수)로 나누고, `src.jsx`는 `createRoot` 진입점으로만 남김 (`index.html`의 `/src.jsx` 참조는 그대로) |
| 기존 테스트 | `test_blank_title`, `test_missing_update`의 이름과 단언은 **바꾸지 않음**. 수정 후 통과하는 것이 P1 완료 조건 |
| 위험 | `FakeTable`이 실제 PostgREST 동작과 다를 수 있음 (예: `update`가 0행이면 `data=[]`). 실제 동작을 흉내 내도록 작성하고, 테스트 DB 확보 후 통합 테스트로 한 번 더 확인 |

### B01 + B04 + B05(API 부분). 제목 검증 (P1)

세 버그는 같은 원인(제목 규칙 부재)이므로 **하나의 공유 타입**으로 함께 고칩니다.

| 항목 | 내용 |
|---|---|
| 수정 대상 파일 | `backend/main.py`, `frontend/App.jsx`(분리 후) |
| 수정 대상 | `Create`, `Patch` 모델. 신규 타입 `Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]`. `create()`의 `# B01` 주석 제거. Frontend 입력 폼(`add`, `<input>`) |
| 변경 내용 | `Create.title: Title`, `Patch.title: Title \| None = None`. Frontend는 `title.trim()`이 비면 "추가" 버튼 비활성화, `maxLength={200}` (서버 검증은 그대로 최종 기준) |
| 직접 영향 | 빈·공백·200자 초과 제목이 POST·PATCH 모두 `422`. 앞뒤 공백이 정리되어 저장되고 응답에도 정리된 값이 나감 |
| 간접 영향 | ① B07을 같이 고치지 않으면 `422` 뒤 입력이 조용히 사라짐 → B07을 같은 묶음에서 처리<br>② `strip_whitespace`는 Python `str.strip()` 기준(탭·줄바꿈·전각 공백 포함)이므로 DB 제약(B05 DB 부분)과 기준을 맞춰야 함<br>③ 이미 DB에 있는 공백 제목은 그대로 남음. 조회에는 영향이 없도록 응답 모델은 별도로 정의함 (아래 위험 참고) |
| 계약 유지 | 필드 이름·선택 여부 동일. 정상 제목의 응답 모양 동일. 오류는 FastAPI 기본 검증 오류 배열 |
| 위험 | 응답용 `Todo` 모델에 같은 `Title` 타입을 쓰면, DB에 남은 기존 불량 행 때문에 **GET이 500으로 깨짐**. 응답 모델의 `title`은 평범한 `str`로 둠 |

### B02. 없는 id PATCH → 404 (P1)

| 항목 | 내용 |
|---|---|
| 수정 대상 파일 | `backend/main.py` |
| 수정 대상 | `update()` 40행 |
| 변경 내용 | `if not rows: raise HTTPException(404)` (DELETE와 같은 형태, 본문 `{"detail": "Not Found"}`) |
| 직접 영향 | 없는 id PATCH가 `404`. PATCH 응답이 항상 `Todo` 한 모양이 됨 (B09 일부 해결) |
| 간접 영향 | Frontend `toggle`이 404를 받게 됨 → B07·B03 수정에서 "이미 삭제된 항목" 처리 필요 (목록에서 제거 + 안내) |
| 계약 유지 | DELETE의 404와 동일한 형식. 성공 경로는 변화 없음 |
| 위험 | 낮음. `{"ok": true}`에 의존하던 클라이언트가 있다면 깨지지만, 현재 Frontend는 PATCH 응답을 읽지 않음 |

### B07. Frontend 응답 상태 확인 (P1)

| 항목 | 내용 |
|---|---|
| 수정 대상 파일 | `frontend/api.js`(신규), `frontend/App.jsx` |
| 수정 대상 | `load`, `add`, `toggle`, `remove`. 신규 `request(path, options)`, `ApiError`, `errorMessage(detail)` |
| 변경 내용 | ① `request()`가 `res.ok`를 확인하고, 실패 시 `detail`을 읽어 `ApiError(status, message)`를 던짐. `detail`이 문자열이면 그대로, 배열이면 각 항목의 `msg`를 이어 붙임 (D3)<br>② 네트워크 실패(`TypeError`)는 "서버에 연결할 수 없습니다"로 변환<br>③ `error` 상태와 화면 상단 오류 표시 추가, 다음 성공 동작에서 지움<br>④ `add`: **성공했을 때만** `setTitle('')`. 실패 시 입력값 유지<br>⑤ `load`: 응답이 배열이 아니면 오류로 처리해 `items`를 덮어쓰지 않음 (`items.map` 크래시 방지)<br>⑥ 첫 로딩 상태 표시로 "할 일 없음"과 "불러오는 중/실패" 구분 |
| 직접 영향 | 서버의 4xx/5xx와 연결 실패가 화면에 표시됨. 입력 유실과 화면 전체 크래시가 사라짐 |
| 간접 영향 | B01·B02의 상태 코드 수정이 사용자에게 전달됨. B06이 아직 안 고쳐진 동안에는 DB 오류가 CORS 오류(`TypeError`)로 보여 "연결할 수 없음"으로만 표시됨 → B06 수정 후 정확한 메시지 |
| 계약 유지 | 요청 URL·메서드·본문 그대로. 응답 해석만 바뀜 |
| 위험 | 컴포넌트 구조 변경(파일 분리)으로 기존 동작이 달라질 수 있음 → 분리만 하는 단계와 동작 변경 단계를 나누어 진행 |

### B03. 완료 토글 후 화면 갱신 (P1)

| 항목 | 내용 |
|---|---|
| 수정 대상 파일 | `frontend/App.jsx` |
| 수정 대상 | `toggle()` (`/* BUG: UI state not refreshed */` 주석 제거) |
| 변경 내용 | PATCH 응답의 `Todo`로 해당 항목만 교체: `setItems(prev => prev.map(i => i.id === row.id ? row : i))`. 404면 항목을 목록에서 제거하고 "이미 삭제된 항목입니다" 표시. 그 밖의 실패는 상태를 바꾸지 않고 오류 표시. 요청 중인 항목의 체크박스는 비활성화 (B11 일부) |
| 직접 영향 | 클릭할 때마다 화면이 서버 결과대로 바뀜. 완료 해제도 가능해짐 |
| 간접 영향 | 전체 `load()` 대신 응답 행만 반영하므로 요청 수가 늘지 않음. 다른 탭의 변경은 반영되지 않음(B11-3, 아래 참조) |
| 계약 유지 | PATCH 성공 응답이 `Todo`라는 기존 계약에 의존. B02 수정으로 이 계약이 항상 성립 |
| 위험 | 낙관적 업데이트는 쓰지 않음(실패 시 되돌리기 로직이 필요해 위험이 큼). 응답이 올 때까지 체크 표시가 늦게 바뀌는 것은 의도된 동작 |

### B06 + B13. DB 오류를 JSON + CORS 헤더로 (P2)

| 항목 | 내용 |
|---|---|
| 수정 대상 파일 | `backend/main.py` |
| 수정 대상 | 앱 미들웨어 구성, 신규 예외 처리기, `create()`의 `data[0]` |
| 변경 내용 | ① `httpx.HTTPError`(연결 실패·타임아웃)용 처리기 → `503 {"detail": "Database unavailable"}`<br>② `postgrest.exceptions.APIError`용 처리기 → `500 {"detail": "Database error"}` (원본 메시지는 서버 로그로만)<br>③ 그 밖의 모든 예외는 **CORS 미들웨어 안쪽**에 둔 catch-all 미들웨어에서 JSON `500`으로 변환하고 로그 기록<br>④ `create()`: `data[0]` 전에 결과를 확인하고, 비어 있으면 `IndexError` 대신 `HTTPException(500, "Insert returned no row")`를 명시적으로 던짐 |
| 직접 영향 | 모든 오류 응답이 JSON이고 CORS 헤더를 가짐. 브라우저가 오류 내용을 읽을 수 있음 |
| 간접 영향 | B07의 오류 메시지가 정확해짐. B14의 환경변수 누락 `KeyError`도 JSON 500이 됨 |
| 계약 유지 | 성공 경로 변화 없음. 오류 본문 키 `detail` 유지 (D3) |
| 위험 | **`@app.exception_handler(Exception)`만 등록하면 안 됨.** Starlette는 `Exception`/`500` 처리기를 가장 바깥의 `ServerErrorMiddleware`에 연결하므로, 여전히 CORS 헤더가 빠짐. 구체적인 예외 클래스 처리기(ExceptionMiddleware, CORS 안쪽에서 동작)와, `add_middleware` 등록 순서(마지막에 등록한 것이 가장 바깥)를 테스트로 검증해야 함. 예외 원문을 응답에 넣으면 내부 정보가 노출되므로 로그로만 남김 |

### B09. `response_model` 선언 (P2)

| 항목 | 내용 |
|---|---|
| 수정 대상 파일 | `backend/main.py` |
| 수정 대상 | 신규 `Todo`(`id: UUID`, `title: str`, `completed: bool`, `created_at: str`), `DeleteResult`(`ok: Literal[True]`) 모델. 4개 라우트 데코레이터 |
| 변경 내용 | `GET` → `list[Todo]`, `POST`/`PATCH` → `Todo`, `DELETE` → `DeleteResult`. 오류 응답은 `responses={404: ..., 422: ..., 503: ...}`로 문서화 |
| 직접 영향 | OpenAPI에 응답 스키마가 생김. 응답에서 4개 외의 컬럼이 걸러짐 |
| 간접 영향 | DB에 컬럼이 추가돼도 응답이 바뀌지 않음. 응답 검증이 추가되므로 DB가 예상 밖 값(`completed=null` 등)을 주면 500이 됨 |
| 계약 유지 | `created_at`을 `str`로 둬 직렬화 형식 유지. `id`는 UUID 표준 표기라 출력 문자열 동일. DELETE는 D2대로 유지 |
| 위험 | 응답 모델에 입력용 `Title` 제약을 재사용하면 기존 불량 행 때문에 GET이 깨짐 (B01 위험과 동일). 응답 모델은 제약 없는 별도 모델로 둠 |

### B11. 중복 제출, 응답 순서 역전, 오래된 상태 (P2)

| 항목 | 내용 |
|---|---|
| 수정 대상 파일 | `frontend/App.jsx` |
| 수정 대상 | `add`, `load`, `toggle`, `remove`, 폼 버튼, 체크박스, 삭제 버튼 |
| 변경 내용 | ① `submitting` 상태로 요청 중 "추가" 버튼·폼 제출 막기<br>② `load()`에 요청 순번(`useRef`)을 두고 가장 최근 요청의 응답만 반영<br>③ 항목별 `pendingIds`로 요청 중인 항목의 체크박스·삭제 버튼 비활성화<br>④ 다른 탭에서 바꾼 상태(B11-3): 토글 응답의 행으로 화면을 덮으므로 **화면은 서버와 일치**하게 됨. 사용자의 의도와 다른 결과가 될 수 있는 점은 남음 |
| 직접 영향 | 중복 생성 방지, 오래된 목록으로 덮어쓰기 방지 |
| 간접 영향 | 느린 네트워크에서 버튼이 잠시 비활성화됨 |
| 계약 유지 | API 변경 없음. ④를 완전히 해결하려면 "목표 상태 지정 + 버전 검사" 같은 계약 변경이 필요해 **이번 범위에서 제외** |
| 위험 | 상태 변수가 늘어 컴포넌트가 복잡해짐 → 요청 로직은 `api.js`에, 상태 갱신은 작은 함수로 분리 |

### B05(DB 부분). DB 제약 추가 (P2, D8 승인 필요)

| 항목 | 내용 |
|---|---|
| 수정 대상 파일 | `supabase/schema.sql`, 신규 `supabase/migrations/20261202_title_check.sql` |
| 변경 내용 | ① 불량 행 조회 SQL (먼저 개수만 확인)<br>② 정리: 앞뒤 공백 정리(`UPDATE ... SET title = btrim(...)`), 빈 제목 행 처리 방법은 **조회 결과를 보고 사용자와 결정** (삭제 또는 `'(제목 없음)'`으로 대체)<br>③ `ALTER TABLE public.todos ADD CONSTRAINT todos_title_check CHECK (title ~ '\S' AND char_length(title) <= 200) NOT VALID;` → 정리 후 `VALIDATE CONSTRAINT`<br>④ `schema.sql`에도 같은 제약 반영 (`CREATE TABLE IF NOT EXISTS`이므로 기존 테이블에는 적용되지 않음을 주석으로 명시) |
| 직접 영향 | API를 거치지 않은 경로(SQL 편집기 등)로도 불량 제목이 들어오지 않음 |
| 간접 영향 | 제약 위반 시 PostgREST가 `APIError`(23514)를 던짐 → B06 처리기에서 `500`. API 검증이 먼저 막으므로 정상 경로에서는 발생하지 않음 |
| 계약 유지 | API 동작 변화 없음 |
| 위험 | **기존 데이터 변경·삭제는 되돌릴 수 없음** → 테스트 프로젝트에서만, 승인 후, 정리 전 백업(`SELECT` 결과 저장). PostgreSQL `btrim` 기본값은 공백(space)만 지우므로 Python `strip()`과 기준이 다름 → 정규식 `\S` 사용. README 규칙대로 테이블 삭제 금지 |

### B08. 오류 응답 형식 정리 (P3)

| 항목 | 내용 |
|---|---|
| 수정 대상 파일 | `backend/main.py`, `frontend/api.js` |
| 수정 대상 | `update()`의 빈 PATCH 판정, `errorMessage()` |
| 변경 내용 | D3에 따라 형식은 통일하지 않고 `detail: string \| array`를 계약으로 문서화. 빈 PATCH 판정을 `exclude_none` 대신 `model_fields_set` 기준으로 바꿔 `{"title": null}`이 "Empty patch"가 아닌 검증 오류로 나가게 함 (`title`은 `None` 불가, `completed`도 `None` 불가로 검증기 추가). `{"foo": 1}`은 D5로 검증 오류가 됨. Frontend는 B07에서 두 형식을 모두 처리 |
| 직접 영향 | 오류 메시지가 실제 원인을 가리킴 |
| 간접 영향 | 없음 (빈 본문 `{}`는 여전히 `"Empty patch"`) |
| 계약 유지 | `detail` 키와 `"Empty patch"` 메시지 유지 |
| 위험 | `{"completed": null}`을 "필드 생략"으로 보내던 클라이언트가 있다면 422가 됨 (현재 Frontend는 해당 없음) |

### B10. 엄격한 타입과 알 수 없는 필드 거부 (P3)

| 항목 | 내용 |
|---|---|
| 수정 대상 파일 | `backend/main.py` |
| 수정 대상 | `Create`, `Patch` 모델 |
| 변경 내용 | `model_config = ConfigDict(extra="forbid")` (D5), `completed: StrictBool \| None` (D6). `title`도 `StrictStr`로 (숫자 `123` 거부는 이미 됨, 확인용) |
| 직접 영향 | `"yes"`, `1`, 알 수 없는 필드가 `422` |
| 간접 영향 | 요청 모델에만 적용. 응답 모델에는 적용하지 않음 |
| 계약 유지 | 문서화된 필드만 보내는 클라이언트에는 변화 없음 |
| 위험 | 외부 클라이언트가 여분의 필드를 보내고 있다면 깨짐 → D5 결정 필요 |

### B12. API 주소·CORS origin 설정화 (P3)

| 항목 | 내용 |
|---|---|
| 수정 대상 파일 | `backend/main.py`, `backend/.env.example`, `frontend/api.js` |
| 변경 내용 | Backend: `CORS_ORIGINS` 환경변수(쉼표 구분), 기본값 `http://localhost:5173,http://127.0.0.1:5173`. Frontend: `const API_BASE = import.meta.env.VITE_API_BASE ?? 'http://localhost:8000'`, 4곳의 하드코딩을 `api.js` 한 곳으로 |
| 직접 영향 | 설정 없이도 기존과 같은 주소로 동작. `127.0.0.1:5173` 접속도 허용 |
| 간접 영향 | 없음 |
| 계약 유지 | 기본값이 기존 값과 같음 |
| 위험 | `CORS_ORIGINS=*`처럼 넓게 설정하는 실수 → `.env.example`에 주의 문구. `.env` 자체는 수정하지 않음 |

### B14. 기동 시 환경변수 검증 (P3)

| 항목 | 내용 |
|---|---|
| 수정 대상 파일 | `backend/main.py`, `backend/test_main.py` |
| 수정 대상 | 신규 `lifespan` 함수, `repo()` |
| 변경 내용 | `lifespan`에서 `SUPABASE_URL`, `SUPABASE_SECRET_KEY` 존재 확인, 없으면 명확한 메시지로 기동 실패. `repo()`의 `os.environ[...]`은 그대로 |
| 직접 영향 | 설정 누락을 첫 요청이 아닌 기동 시점에 발견 |
| 간접 영향 | `with TestClient(app)` 형태의 테스트는 `lifespan`을 실행하므로, `.env`가 없는 환경(CI)에서 테스트가 실패할 수 있음 → 테스트 fixture에서 더미 환경변수를 `monkeypatch`로 설정 |
| 계약 유지 | API 변화 없음 |
| 위험 | 위 테스트 환경 문제. `--reload` 개발 중에도 `.env`가 필수가 됨 (README 절차상 이미 필수) |

### B15. 보조 정렬 키 (P4)

| 항목 | 내용 |
|---|---|
| 수정 대상 파일 | `backend/main.py` |
| 수정 대상 | `get()` |
| 변경 내용 | `.order('created_at').order('id')` |
| 직접 영향 | 동률 행의 순서가 항상 같음 |
| 간접 영향 | 없음. `created_at`이 다른 행의 순서는 그대로 |
| 계약 유지 | 기본 정렬 기준 유지 |
| 위험 | 매우 낮음. `FakeTable.order`가 여러 번 호출되는 것을 지원해야 함 |

---

## 3. 수정 순서

각 단계는 **실패하는 테스트 추가 → 수정 → 해당 단계 재테스트 + 전체 회귀 테스트 통과** 순서로 진행하고, 단계마다 기준 커밋을 남깁니다.

| 단계 | 내용 | 버그 | 완료 조건 |
|---|---|---|---|
| 0 | D1~D9 결정, 백업(git init + 기준 커밋), `/openapi.json` 저장, 테스트 기반 구축(§2.0) | – | 기존 2개 테스트가 **여전히 기존대로 실패**하고, 새 정상 경로 테스트(GET/POST/PATCH/DELETE)는 통과 |
| 1 | 제목 검증 공유 타입 | B01, B04, B05(API) | `test_blank_title` 통과 |
| 2 | 없는 id PATCH 404 | B02 | `test_missing_update` 통과 → **pytest 전체 통과** |
| 3 | Frontend 파일 분리 (동작 변경 없음) + 테스트 도구 | (준비) | 빌드 성공, 수동 확인 결과가 기준선과 동일 |
| 4 | Frontend 오류 처리 + 토글 갱신 + 중복 제출 방지 | B07, B03, B11-① | Frontend 테스트 통과, 브라우저 수동 확인 |
| 5 | 예외 처리·CORS | B06, B13 | 오류 응답이 JSON이고 CORS 헤더 포함 (테스트로 확인) |
| 6 | 응답 모델 | B09 | `/openapi.json` 비교: 응답 스키마만 추가되고 나머지 동일 |
| 7 | Frontend 순서 역전·항목별 진행 상태 | B11-②③ | Frontend 테스트 통과 |
| 8 | 오류 형식·엄격 검증 | B08, B10 | 계약 테스트 통과 |
| 9 | 설정·기동 검증·정렬 | B12, B14, B15 | 기본값으로 기존과 같게 동작 |
| 10 | DB 제약 (테스트 DB 확보 + 별도 승인 후) | B05(DB) | 마이그레이션 적용 후 통합 테스트 통과 |
| 11 | 문서 갱신: README의 "B01/B02는 의도적으로 실패한다" 문구, bug-report 상태 | – | – |

단계 1~4가 P1 묶음입니다. bug-report의 권고대로 B01은 B04·B07과, B03은 B07과 **같은 배포 단위**로 묶어야 하므로, 단계 1~4가 모두 끝나기 전에는 중간 상태를 "수정 완료"로 보지 않습니다.

---

## 4. 재테스트 항목 (버그별 수정 확인)

자동 = pytest 또는 Vitest로 작성. 수동 = 브라우저 확인. 통합 = 테스트 DB 확보 후.

| 버그 | 재테스트 항목 | 기대 결과 | 방식 |
|---|---|---|---|
| B01 | POST `{"title": ""}`, `{"title": "   "}`, `{"title": "\t\n"}` | 모두 `422`, 저장되지 않음 | 자동 (기존 `test_blank_title` 포함) |
| B01 | 화면에서 빈 값·공백 입력 | "추가" 버튼 비활성화 | 자동(Vitest) + 수동 |
| B02 | PATCH 없는 UUID `{"completed": true}` | `404 {"detail": "Not Found"}` | 자동 (기존 `test_missing_update` 포함) |
| B03 | 체크박스 클릭 → 다시 클릭 | 클릭마다 화면 상태 반전, 새로고침 후에도 동일 | 자동(Vitest, API 대역) + 수동 + 통합 |
| B03 | 다른 탭에서 지운 항목 토글 | 항목이 목록에서 사라지고 안내 표시 | 자동(Vitest) |
| B04 | 존재하는 항목에 PATCH `{"title": "   "}`, `{"title": ""}` | `422`, 제목 변경 없음 | 자동 |
| B05 | POST `{"title": "  a  "}` | `201`, 응답·저장 값 `"a"` | 자동 |
| B05 | POST 200자 / 201자 제목 | `201` / `422` | 자동 |
| B05 | (DB) SQL로 공백 제목 직접 INSERT | 제약 위반 오류 | 통합 |
| B06 | 대역이 `httpx.ConnectError`를 던질 때 GET·POST·PATCH·DELETE (`Origin: http://localhost:5173`) | `503` JSON, `access-control-allow-origin` 헤더 있음 | 자동 |
| B06 | 대역이 `APIError`·`RuntimeError`를 던질 때 | `500` JSON, CORS 헤더 있음, 응답에 내부 메시지 없음 | 자동 |
| B07 | 서버가 `422` 반환 시 "추가" | 오류 표시, 입력값 유지 | 자동(Vitest) + 수동 |
| B07 | 서버 꺼진 상태로 페이지 열기 | "서버에 연결할 수 없습니다" 표시, 크래시 없음 | 자동(Vitest) + 수동 |
| B07 | GET이 `{"detail": ...}` 반환 | 오류 표시, 화면 크래시 없음 | 자동(Vitest) |
| B07 | 삭제 시 `404` | 안내 표시 후 목록 재조회 | 자동(Vitest) |
| B08 | PATCH `{}` / `{"title": null}` / `{"foo": 1}` | `"Empty patch"` / 검증 오류(`title`) / 검증 오류(`foo`) | 자동 |
| B09 | `/openapi.json`의 4개 경로 응답 스키마 | `Todo`, `Todo[]`, `DeleteResult` 참조 | 자동 |
| B09 | 대역이 여분 컬럼을 포함한 행을 돌려줄 때 | 응답에 4개 필드만 | 자동 |
| B10 | PATCH `{"completed": "yes"}`, `{"completed": 1}` | `422` | 자동 |
| B10 | POST `{"title": "a", "completed": true, "id": "x"}` | `422` | 자동 |
| B11 | "추가" 빠르게 두 번 클릭 (느린 응답 대역) | 요청 1건 | 자동(Vitest) + 수동(throttling) |
| B11 | 늦게 도착한 이전 GET 응답 | 화면에 반영되지 않음 | 자동(Vitest) |
| B12 | `CORS_ORIGINS` 미설정 시 5173, 127.0.0.1:5173 preflight / 5174 preflight | `200` / `400` | 자동 |
| B12 | `CORS_ORIGINS=http://localhost:5174` | 5174 preflight `200` | 자동 |
| B13 | 대역의 insert 결과가 빈 배열 | `500` JSON, CORS 헤더 있음 | 자동 |
| B14 | 환경변수 없이 `lifespan` 실행 | 명확한 메시지로 기동 실패 | 자동 |
| B15 | `created_at`이 같은 행 여러 개 조회 | `id` 순으로 일정 | 자동(대역) + 통합 |

---

## 5. 회귀 테스트 항목 (기존 동작 보존 확인)

| # | 항목 | 기대 결과 | 방식 |
|---|---|---|---|
| R1 | 기존 테스트 2개 (`test_blank_title`, `test_missing_update`) | 통과, 단언 변경 없음 | 자동 |
| R2 | `GET /api/todos` | `200`, 배열, `created_at` 오름차순, 각 원소 4개 필드 | 자동 |
| R3 | `POST /api/todos {"title": "장보기"}` | `201`, `{id, title:"장보기", completed:false, created_at}` | 자동 |
| R4 | 존재하는 항목 PATCH `{"completed": true}` / `{"title": "새 제목"}` | `200`, 수정된 `Todo` | 자동 |
| R5 | 존재하는 항목 DELETE | `200 {"ok": true}` | 자동 |
| R6 | 없는 id DELETE | `404 {"detail": "Not Found"}` | 자동 |
| R7 | PATCH `{}` | `422 {"detail": "Empty patch"}` | 자동 |
| R8 | 경로의 id가 UUID가 아님 (`/api/todos/abc`) | `422` (기존과 동일) | 자동 |
| R9 | `created_at` 문자열이 DB가 준 값과 바이트 단위로 같음 | 동일 | 자동 |
| R10 | CORS preflight `Origin: http://localhost:5173` | `200`, 허용 헤더 (baseline BE-4) | 자동 |
| R11 | `/openapi.json` 변경 전후 비교 | 경로·메서드·요청 스키마는 §1.2 변경분 외 동일 | 자동(스크립트 diff) |
| R12 | 서버 기동 (`uvicorn main:app`) | 정상 기동 (baseline BE-2) | 수동 |
| R13 | `vite build` | 성공 (baseline FE-2) | 자동 |
| R14 | 화면: 목록 표시 → 추가 → 토글 → 삭제 → 새로고침 | 모든 단계에서 화면과 DB 일치 | 수동 + 통합 |
| R15 | 화면: 한글 제목 입력·표시 | 정상 | 수동 |
| R16 | 브라우저가 Supabase에 직접 요청하지 않음, 응답·번들에 키 없음 | 확인 | 수동(개발자 도구 Network, 번들 검색) |
| R17 | (DB) 실제 영속성: 등록 후 서버 재시작 → 조회 | 유지됨 (README 절차) | 통합 |

---

## 6. 예상 위험 요소와 대응

| # | 위험 | 가능성 | 영향 | 대응 |
|---|---|---|---|---|
| K1 | **실제 DB에 연결할 수 없음** (baseline DB-2). DB를 거치는 동작은 대역으로만 검증됨 | 확정 | 높음 | 대역을 PostgREST 동작에 맞게 작성. 테스트 전용 Supabase 프로젝트 확보 후 통합 테스트(§4 "통합", R14·R17)를 별도로 실행. 확보 전에는 "대역 기준 통과"로만 보고 |
| K2 | Starlette 예외 처리기 위치 때문에 B06 수정 후에도 CORS 헤더가 빠짐 | 중간 | 중간 | §2 B06 참고. CORS 헤더를 단언하는 테스트로 검증 |
| K3 | 응답 모델에 입력 제약을 재사용해 기존 불량 행이 있는 DB에서 GET이 500 | 중간 | 높음 | 응답 모델은 제약 없는 별도 모델. 불량 행이 든 대역으로 GET 테스트 |
| K4 | `created_at` 직렬화 형식 변경 | 중간 | 중간 | `str`로 선언, R9로 검증 |
| K5 | DB 정리 SQL로 데이터 손실 | 낮음 | 높음 | 테스트 프로젝트에서만, 별도 승인, 사전 `SELECT` 백업, `NOT VALID` → `VALIDATE` 2단계 |
| K6 | Python `strip()`과 PostgreSQL `btrim` 기준 차이로 API 통과 값이 DB에서 거부 | 낮음 | 중간 | DB 제약을 정규식 `\S`로 작성, 탭·줄바꿈·전각 공백 케이스를 통합 테스트에 포함 |
| K7 | Frontend 파일 분리 중 동작 변화 | 중간 | 중간 | 분리(단계 3)와 동작 변경(단계 4)을 다른 커밋으로. 분리 직후 수동 확인 |
| K8 | `extra="forbid"`, `StrictBool`이 알려지지 않은 외부 클라이언트를 깨뜨림 | 낮음 | 중간 | D5·D6 결정. 깨질 우려가 있으면 P3 단계를 보류 |
| K9 | 의존성 버전 미고정 (pytest 10에서 anyio 플러그인 문제, baseline 경고) | 중간 | 낮음 | 이번 범위에서는 버전 고정을 하지 않되, 수정 시작 시점의 버전을 기록. 별도 작업으로 제안 |
| K10 | 저장소가 git이 아니어서 되돌리기 어려움 | 확정 | 중간 | D9: 착수 전 `git init` + 기준 커밋 |
| K11 | `lifespan` 추가로 `.env` 없는 환경에서 테스트 실패 | 중간 | 낮음 | 테스트 fixture에서 더미 환경변수 설정 |
| K12 | 다른 탭에서 바꾼 상태와의 충돌(B11-③)은 완전히 해결되지 않음 | 확정 | 낮음 | 화면을 서버 결과에 맞추는 수준까지만 처리하고 문서에 한계로 기록. 완전한 해결은 계약 변경이 필요하므로 범위 밖 |

---

## 7. 범위 밖

- 인증 추가, secret key 사용 구조 변경 (README가 명시한 실습 전제, bug-report §5 참고)
- 제목 수정 UI 추가 (기능 추가이며 버그 수정이 아님)
- 의존성 버전 고정, Python 가상환경, `package-lock.json` 생성 (별도 작업 제안)
- E2E 테스트 도구(Playwright 등) 도입

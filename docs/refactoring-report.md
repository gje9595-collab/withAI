# legacy-v1 리팩토링 보고서

- 작성일: 2026-12-03
- 상태: **리팩토링 구현·검증 완료 (§10)**. 리팩토링 전후 테스트 결과가 같음. B05(DB) 마이그레이션은 사용자 실행 대기 (§10.6).
- 기준 문서: [fix-plan.md](fix-plan.md) §1 (API 계약), [test-report.md](test-report.md) §1~6 (재테스트, 회귀 테스트)
- 원칙
  - 외부 동작(API 계약, 사용자 기능)은 바꾸지 않습니다.
  - 테스트 파일과 기대값은 바꾸거나 지우지 않습니다.
  - 리팩토링 전후에 같은 테스트 세트를 실행해 결과를 비교합니다.

---

## 1. 전제 조건: STEP 7~8 필수 테스트 상태

2026-12-03에 다시 확인한 결과입니다.

| 구분 | 테스트 | 결과 | 비고 |
|---|---|---|---|
| 재테스트 B01·B02 | `test_main.py::test_blank_title`, `test_missing_update` | **PASS** | 메모리 대역 기준 |
| 재테스트 B03 | Playwright `integration` B03 2개 | **PASS** | API 대역 기준 |
| 재테스트 B03 | Playwright `e2e` (실제 Backend + DB) | **PASS** (로컬 대역 DB) / **SKIP** (실습용 Supabase) | |
| 회귀 REG-001~005 | pytest 메모리 대역, 로컬 대역 DB, E2E | **PASS** | |
| 회귀 REG-006·007 | 서버 재시작, 새로고침 후 DB·UI 일치 | **PASS** (로컬 대역 DB) / **SKIP** (실습용 Supabase) | |
| 전체 자동 테스트 | `pytest` / Playwright `integration` | 45 passed, 3 skipped / 8 passed | SKIP 3개는 테스트 DB 전용(`realdb`) 테스트 |

**판정: 조건부 충족.** FAIL은 없습니다. 하지만 실습용 Supabase 기준 테스트(B03 E2E, REG-006, REG-007)가 아직 **미실행(SKIP)**입니다.
- 원인: `backend/.env` 호스트의 DNS 조회가 실패합니다(errno 11001, 2026-12-03 재확인).
- 지시("필수 테스트가 실패하거나 미실행이면 완료 처리하지 마")에 따라, 이 항목이 해소되기 전에는 리팩토링을 **완료로 처리하지 않습니다**.
- 해소 방법은 §8에서 승인을 요청합니다.

---

## 2. 현재 구조와 책임 분석

### 2.1 Backend: `backend/main.py` (한 파일, 약 145행)

| 책임 | 위치 | 비고 |
|---|---|---|
| 설정 (환경변수 검증, CORS origin) | 21-31, 48-53행 | |
| 오류 처리 (예외 미들웨어, `httpx.HTTPError` → 503, `APIError` → 500) | 36-68행 | 미들웨어 **등록 순서가 계약의 일부**입니다. CORS보다 먼저 등록해야 오류 응답에도 CORS 헤더가 붙습니다 (fix-plan K2) |
| DB 연결 (`repo()`) | 70-72행 | `lru_cache` 싱글턴. 테스트는 이것을 의존성 대역으로 바꿉니다 |
| 입력·응답 스키마 (`Title`, `Create`, `Patch`, `Todo`, `DeleteResult`) | 75-108행 | 제목 검증은 이미 `Title` 하나로 공용화되어 있습니다 |
| 라우터 + 데이터 접근 | 114-143행 | 라우트 함수가 쿼리 빌더(`select/order/insert/update/eq/delete`)를 직접 호출합니다 |

중복과 문제점
- **B-D1**: `rows = db.<op>.eq('id', str(key)).execute().data` → `if not rows: raise HTTPException(404)` 형태가 PATCH와 DELETE에 반복됩니다 (131-133, 139-141행).
- **B-D2**: 쿼리 작성(데이터 접근)과 HTTP 의미(404, 422, 500 결정)가 라우트 함수 안에 섞여 있습니다.
- **B-D3**: 설정, 오류 처리, 스키마, 라우트가 한 파일에 있습니다. 다만 145행 규모라 지금 당장 읽기 어려운 수준은 아닙니다.

### 2.2 Frontend: `frontend/src.jsx` (한 파일, 약 105행)

| 책임 | 위치 |
|---|---|
| API 주소 설정, 오류 타입(`ApiError`), 오류 메시지 변환, 공통 요청 함수 `request()` | 5-30행 |
| 화면 상태와 동작 (`load`, `add`, `toggle`, `remove`) | 32-97행 |
| 렌더링 | 99-104행 |

중복과 문제점
- **F-D1**: API 경로 문자열이 흩어져 있습니다. `'/api/todos'` 2회, `'/api/todos/'+t.id` 2회. 호출부마다 메서드와 본문을 직접 조립합니다. B07 수정으로 공통 `request()`는 이미 있지만, "할 일 API"라는 단위의 모듈은 없습니다.
- **F-D2**: `toggle`과 `remove`가 같은 뼈대를 반복합니다. 진행 중이면 무시, `setPending(true)`, `try/catch/finally`, 404일 때 `'이미 삭제된 항목입니다'` (70-96행).
- **F-D3**: 요청 계층과 화면 컴포넌트가 한 파일에 있어, 요청 계층만 따로 테스트하거나 재사용할 수 없습니다.

### 2.3 공통 (입력 검증, 예외 처리, 테스트 재사용성)

| 항목 | 현황 | 판단 |
|---|---|---|
| 입력 검증 | Backend는 `Title` 타입 하나로 POST·PATCH가 공유합니다. Frontend는 `trim()` 검사와 `maxLength`를 씁니다 | 추가 작업 불필요 |
| 예외 처리 | Backend는 핸들러 3개로 모여 있습니다. Frontend는 `request()`가 `ApiError`로 통일합니다 | 위치만 정리 (§3, §4) |
| 테스트 재사용성 | E2E 헬퍼(`isApiCall`, `openApp`, 생성·정리 함수)가 `todo.spec.js`와 `regression.todo.spec.js`에 중복되어 있습니다. pytest의 `client` fixture도 두 파일에 중복되어 있습니다 | **이번에는 손대지 않음**. 테스트 코드를 바꾸면 "전후 같은 테스트로 비교"한다는 전제가 깨집니다. 리팩토링을 검증한 뒤 별도 작업으로 제안합니다 |

---

## 3. Backend: Router / Service / Repository 분리 검토

### 3.1 테스트가 고정하는 지점 (변경 불가)

테스트 파일을 바꿀 수 없으므로, 아래 이름과 동작은 그대로 유지해야 합니다.

| 테스트가 쓰는 것 | 사용처 | 제약 |
|---|---|---|
| `from main import app, repo, Create, Patch` | conftest, test_main, test_bug_repro, test_regression | `main` 모듈에서 계속 import할 수 있어야 함 |
| `app.dependency_overrides[repo] = FakeTable` | conftest | 라우트는 계속 `Depends(repo)`로 **쿼리 빌더 객체**를 받아야 함 |
| `main.create(Create(...), db=fake_db)`, `main.get(db=fake_db)` | test_b13, test_b15 | 라우트 함수 이름과 `db` 인자를 유지해야 함 |
| `main.repo.cache_clear()` | test_b14, test_regression | `repo`가 계속 `lru_cache` 함수여야 함 |
| `fake_db.order_calls == ["created_at", "id"]` | test_b15 | 정렬 호출 순서 유지 |
| 미들웨어·핸들러 동작 (503/500 JSON + CORS 헤더) | test_b06 | 등록 순서 유지 |

### 3.2 선택지 비교

| 안 | 내용 | 장점 | 단점·위험 | 판단 |
|---|---|---|---|---|
| A. 현행 유지 | 분리하지 않음 | 위험 없음 | B-D1, B-D2가 남음 | – |
| **B. Repository + 모듈 분리 (권장)** | 데이터 접근을 `TodoRepository`(테이블 객체를 감싸는 클래스)로 옮기고, 스키마·오류 처리·설정을 별도 모듈로 나눔. 라우트는 `main.py`에 남김 | B-D1~D3 해소. 테스트 고정 지점을 모두 지킬 수 있음 | import 순환, 미들웨어 등록 순서 실수 가능성 (§6) | **권장** |
| C. Router + Service + Repository 3계층 | B에 Service 계층 추가, `APIRouter`로 라우트 이동 | 구조가 교과서적 | Service에 담을 규칙이 거의 없음(빈 PATCH 확인, 0행이면 404 정도). 계층만 늘고 이득이 적음(YAGNI). `APIRouter`로 옮기면 `main.create`·`main.get` 직접 호출 테스트를 위해 재노출이 필요함 | 지금은 **불필요**. 규칙이 늘어나면(인증, 소유자 검사 등) 그때 도입 |

### 3.3 권장안(B)의 목표 구조

```
backend/
  main.py          앱 조립 + 라우트 4개 (get/create/update/delete), repo 의존성
                   기존 공개 이름 재노출: Create, Patch, Todo, DeleteResult
  settings.py      REQUIRED_ENV, CORS_ORIGINS, lifespan(환경변수 검증)
  errors.py        install_error_handlers(app): 예외→JSON 미들웨어, 503·500 핸들러
  schemas.py       Title, Create, Patch, Todo, DeleteResult
  repository.py    TodoRepository(table): list(), create(title), update(id, values), delete(id)
                   → 행 dict 또는 None(0행). HTTP 예외는 던지지 않음
```

라우트는 다음처럼 됩니다. 시그니처와 동작은 같습니다.

```python
@app.patch('/api/todos/{key}', response_model=Todo, responses={**NOT_FOUND, **DB_ERRORS})
def update(key: UUID, body: Patch, db=Depends(repo)):
    values = body.model_dump(exclude_unset=True)
    if not values: raise HTTPException(422, 'Empty patch')
    return found_or_404(TodoRepository(db).update(key, values))
```

`repo()`는 지금처럼 supabase 테이블 객체를 돌려줍니다. 그래서 `FakeTable` 대역과 `realdb` 테스트가 수정 없이 동작합니다.

---

## 4. Frontend: 중복 API 호출의 공통 모듈 분리 검토

| 안 | 내용 | 판단 |
|---|---|---|
| **A. `api.js` 분리 (권장)** | `API_BASE`, `ApiError`, `errorMessage`, `request`를 옮기고 `todoApi = { list(), create(title), update(id, patch), remove(id) }`를 추가함. `src.jsx`는 `todoApi`만 사용 | F-D1, F-D3 해소. 요청 형식(URL, 메서드, 헤더, 본문)은 바이트 단위로 같게 유지 |
| **B. 컴포넌트 안 공통 함수 (권장, A와 함께)** | `toggle`·`remove`의 공통 뼈대를 `runForItem(t, action, on404)` 하나로 합침. 404 문구는 상수로 둠 | F-D2 해소. 동작·문구 유지 |
| C. `App.jsx` 분리 + Vitest 도입 | 컴포넌트 파일 분리, 단위 테스트 도구 추가 | 이번 범위 밖. 새 의존성이 필요하고 fix-plan에서도 Playwright로 대체했음. `index.html`의 `/src.jsx` 진입점은 유지 |

유지할 동작 (Playwright 테스트가 확인함)
- B07: 실패하면 입력값 유지, `role="alert"` 표시
- B11: 중복 제출 방지(`submittingRef`), 오래된 목록 응답 무시(`loadSeq`)
- B03: PATCH 응답 행으로 화면 갱신
- 요청 URL이 `http://localhost:8000/api/todos[/id]`일 것 (API 대역 `mock-api.js`의 패턴)

---

## 5. 변경 범위

| 파일 | 변경 | API·기능 영향 |
|---|---|---|
| `backend/main.py` | 수정 (라우트만 남기고 나머지는 모듈로 이동, 공개 이름 재노출) | 없음 (목표) |
| `backend/settings.py`, `errors.py`, `schemas.py`, `repository.py` | 신규 | 없음 |
| `frontend/src.jsx` | 수정 (`todoApi` 사용, 공통 함수) | 없음 (목표) |
| `frontend/api.js` | 신규 | 없음 |
| 테스트 파일 전부, `conftest.py`, `playwright.config.js`, `.env`, `supabase/` | **변경하지 않음** | – |

계약 확인 장치 (테스트 외에 추가로 확인)
- `/openapi.json`을 리팩토링 전후에 저장해 비교합니다. 모듈 경로가 바뀌어도 스키마 이름, 경로, 메서드, 요청·응답 스키마가 같아야 합니다 (fix-plan R11).
- `vite build` 결과는 임시 폴더에 만들어 성공 여부만 확인합니다. 저장소의 `frontend/dist`는 건드리지 않습니다.

---

## 6. 위험과 대응

| # | 위험 | 가능성 | 영향 | 대응 |
|---|---|---|---|---|
| RK1 | 미들웨어·핸들러 등록 순서가 바뀌어 오류 응답의 CORS 헤더가 빠짐 (fix-plan K2) | 중간 | 높음 | `install_error_handlers`가 CORS 등록 **전에** 호출되도록 고정. `test_b06_*` 6개로 확인 |
| RK2 | 테스트가 쓰는 이름(`main.repo`, `main.create`, `main.get`, `Create`, `Patch`)이 사라지거나 다른 객체가 됨 | 중간 | 높음 | §3.1 표를 체크리스트로 사용. `repo`는 `main.py`에 그대로 둠 |
| RK3 | 스키마를 옮기면서 OpenAPI 컴포넌트 이름이 바뀜 (예: 모듈 경로 접두어) | 낮음 | 중간 | `/openapi.json` 전후 비교 (§5) |
| RK4 | 순환 import (`main` ↔ `errors`/`schemas`) | 낮음 | 낮음 | 하위 모듈은 `main`을 import하지 않음 |
| RK5 | Frontend 요청 형식이 미세하게 바뀜 (헤더 유무, 본문 직렬화, URL 끝 `/`) | 낮음 | 중간 | `request()` 본문은 그대로 옮김. B03 테스트의 PATCH 본문 단언과 API 대역 URL 패턴으로 확인 |
| RK6 | `toggle`·`remove` 통합 중 B11 동작(진행 중 무시, 삭제 후 재조회) 변화 | 중간 | 중간 | `remove`의 `finally` 뒤 `await load()` 순서 유지. B11 테스트 2개로 확인 |
| RK7 | 실습용 Supabase 기준 테스트가 계속 SKIP이라 실제 DB 경로 회귀를 놓침 | 확정 | 중간 | 로컬 대역 DB로 전후 비교는 가능함. 실제 DB 확인은 §8 결정에 따름 |
| RK8 | 저장소가 git이 아니어서 되돌리기 어려움 | 확정 | 중간 | 착수 전에 변경 대상 파일의 백업 복사본을 만들고 경로를 이 문서에 기록 |

---

## 7. 테스트 계획 (리팩토링 전후 동일)

같은 명령, 같은 테스트 파일, 같은 기대값으로 리팩토링 직전과 직후에 각각 실행해 결과를 비교합니다.

| # | 테스트 | 명령 | 리팩토링 전 기준 (2026-12-03) |
|---|---|---|---|
| T1 | Backend 전체 (재테스트 B01·B02, 회귀 REG-001~005, 버그 재현 B04~B15) | `cd backend && python -m pytest -p no:cacheprovider -v` | 45 passed, 3 skipped |
| T2 | Frontend 통합 (B03, B07, B11) | `cd frontend && npx playwright test --project=integration` | 8 passed |
| T3 | 빌드 | `npx vite build --outDir <임시 폴더>` | 성공 |
| T4 | OpenAPI 계약 비교 | `/openapi.json` 저장 후 diff | (전 단계에서 저장) |
| T5 | DB 경로 (REG-001~006) | `RUN_REAL_DB_TESTS=1 python -m pytest test_regression.py -k "test_db or reg006"` | 로컬 대역 DB: 2 passed / 실습용 Supabase: SKIP |
| T6 | E2E (B03, REG-001~007) | `npx playwright test --project=e2e` | 로컬 대역 DB: 8 passed, 1 skipped(`fixme`: 제목 수정 UI 없음) / 실습용 Supabase: SKIP |

완료 조건: T1~T6이 리팩토링 전과 같은 결과여야 합니다(새 FAIL 없음). 그리고 §1의 미실행 항목이 해소되어야 합니다. 둘 중 하나라도 충족하지 못하면 완료로 처리하지 않고 상태를 그대로 보고합니다.

---

## 8. 승인 요청

1. **리팩토링 범위**: §3.3(Backend 안 B) + §4(Frontend 안 A+B)로 진행해도 될까요? Service 계층(안 C)과 테스트 헬퍼 정리는 제외합니다.
2. **실제 DB 미실행 항목 해소 방법**: 다음 중 하나가 필요합니다.
   - (가) 테스트용 Supabase 프로젝트를 준비해 `backend/.env`를 갱신한다 (쓰기 테스트 승인 포함).
   - (나) Docker Desktop을 켜고 로컬 PostgreSQL + PostgREST 컨테이너로 테스트 DB를 만든다. 이미지를 내려받아야 하고, `schema.sql`을 적용합니다.
   - (다) 로컬 대역 DB 기준으로만 비교하고, 실제 DB 항목은 SKIP으로 남긴다. 이 경우 리팩토링은 "완료"가 아니라 "대역 기준 검증됨"으로 보고합니다.

---

## 9. 리팩토링 전 기준 상태 (Refactoring Baseline)

- 확보일: 2026-12-03
- 이 단계에서는 애플리케이션 소스 코드를 수정하지 않았습니다. 새로 만든 것은 백업 폴더와 이 문서 내용뿐입니다.

### 9.1 Git 저장소 여부

| 확인 | 결과 |
|---|---|
| `git rev-parse --is-inside-work-tree` | `fatal: not a git repository` → **Git 저장소 아님** (상위 폴더 포함) |
| Git 설치 | 2.56.1 (설치됨) |

Git으로 되돌릴 수 없으므로 아래와 같이 파일을 복사해 백업했습니다 (§6 RK8). `git init`은 STEP 10(작은 커밋) 범위라 이번에는 실행하지 않았습니다.

### 9.2 백업

- 위치: `backup/refactoring-baseline-2026-12-03/` (원래 폴더 구조를 그대로 유지)
- 무결성 확인용 해시: 같은 폴더의 `SHA256SUMS`. 리팩토링 후 아래 명령으로 테스트 파일이 그대로인지 확인합니다.
  `sha256sum -c backup/refactoring-baseline-2026-12-03/SHA256SUMS` (프로젝트 루트에서 실행. 변경 대상 2개만 달라져야 함)

| 구분 | 파일 | 목적 |
|---|---|---|
| 변경 대상 | `backend/main.py`, `frontend/src.jsx` | 되돌리기 |
| 변경하지 않을 파일 (해시 비교용) | `frontend/index.html`, `frontend/package.json`, `frontend/playwright.config.js`, `backend/conftest.py`, `backend/test_main.py`, `backend/test_bug_repro.py`, `backend/test_regression.py`, `backend/testing/fake_postgrest.py`, `frontend/e2e/*.spec.js` 3개, `frontend/e2e/support/*.js` 2개 | 테스트·기대값이 바뀌지 않았음을 증명 |
| 계약 | `openapi.json` | §9.4 |

되돌리는 방법: 백업 폴더의 `backend/main.py`, `frontend/src.jsx`를 원래 위치에 복사하고, 리팩토링으로 새로 만든 파일(`settings.py`, `errors.py`, `schemas.py`, `repository.py`, `api.js`)을 지웁니다.

### 9.3 변경 대상 파일 규모

| 파일 | 전체 줄 | 빈 줄 제외 | 바이트 | SHA-256 (앞 16자리) |
|---|---|---|---|---|
| `backend/main.py` | 141 | 102 | 5,105 | `0ed09ffee51fa640` |
| `frontend/src.jsx` | 106 | 95 | 4,036 | `ccaba79420296f01` |
| 합계 | 247 | 197 | 9,141 | |

### 9.4 API 계약: `/openapi.json`

- 저장 위치: `backup/refactoring-baseline-2026-12-03/openapi.json` (키 정렬, 들여쓰기 2칸, SHA-256 `04b7dfeb9085ff65…`)
- 저장 방법: 앱의 `GET /openapi.json` 응답을 저장했습니다. 그 뒤 실제로 띄운 uvicorn 서버(포트 8000)의 응답과 비교해 **같음**을 확인했습니다.
- 내용 요약
  - 경로: `/api/todos` [get, post], `/api/todos/{key}` [patch, delete]
  - 스키마: `Create`, `DeleteResult`, `HTTPValidationError`, `Patch`, `Todo`, `ValidationError`
- 리팩토링 후 같은 방법으로 저장해 diff가 없어야 합니다 (§7 T4).

### 9.5 테스트 결과 (기준값)

| # | 테스트 | 수준 | 결과 | 비고 |
|---|---|---|---|---|
| T1 | `pytest` 전체: 재테스트 B01·B02, 회귀 REG-001~005, 버그 재현 B04~B15 | Unit / Integration (메모리 대역) | **45 PASS, 3 SKIP**, FAIL 0 | SKIP 3개: `test_b05_db_rejects_blank_title`, `test_reg001_005_crud_against_test_db`, `test_reg006_data_survives_backend_restart`. 모두 `realdb` 표식이 있어 `RUN_REAL_DB_TESTS=1`이 없으면 의도적으로 제외됨. 이 중 2개는 T5에서 실행 |
| T2 | Playwright `integration`: B03 2개, B07 4개, B11 2개 | Integration (브라우저 + API 대역) | **8 PASS** | |
| T3 | `vite build` (출력은 임시 폴더) | 빌드 | **PASS** | `index.js` 225.86 kB (gzip 70.58 kB) |
| T4 | `/openapi.json` | 계약 | **저장 완료** | 비교는 리팩토링 후 |
| T5 | `test_regression.py -k "test_db or reg006"` (REG-001~006) | Integration-DB (**로컬 대역 DB**) | **2 PASS** | |
| T6 | Playwright `e2e`: 재테스트 B03, 회귀 REG-001~007 | E2E (실제 브라우저 + 실제 Backend + **로컬 대역 DB**) | **8 PASS, 1 SKIP** | SKIP: `화면에서 제목을 수정한다` (`test.fixme`). 화면에 제목 수정 기능이 없음 (REG-003은 API 수준으로 검증) |
| T5′, T6′ | T5·T6을 **실습용 Supabase**로 실행 | Integration-DB / E2E | **SKIP (미실행)** | §9.6. 연결할 수 없음 |
| – | `test_b05_db_rejects_blank_title` | Integration-DB | **SKIP (미실행)** | 실제 PostgreSQL 제약을 확인하는 테스트. 대역 DB로는 의미가 없어 제외. REG 범위 밖 |

테스트 데이터 정리
- 대역 DB에 테스트와 무관한 행 1개를 미리 넣었습니다.
- T5·T6이 끝난 뒤 남은 행은 그 1개뿐이었고(같은 `id`), 테스트 접두어가 붙은 행은 0개였습니다.
- 대역 DB 서버와 Backend 서버는 종료했고, 대역 DB 데이터 파일(임시 폴더)은 지웠습니다.

기준 판정: FAIL은 없습니다. 실습용 Supabase 기준 항목(T5′, T6′)은 **미실행**입니다. 리팩토링 후에도 이 항목이 미실행이면 §7의 완료 조건을 충족하지 못합니다.

### 9.6 Supabase 연결 실패 원인과 해결 방안

진단 결과 (비밀 값은 출력·기록하지 않음)

| 확인 | 결과 | 해석 |
|---|---|---|
| `.env` 파일 형식 | BOM 없음, CRLF 줄바꿈, 값에 따옴표나 앞뒤 공백 없음 | `python-dotenv`가 정상적으로 읽음 |
| `SUPABASE_URL` 형식 | `https://<ref>.supabase.co`, 경로 없음, ref는 소문자 20자 | Supabase 프로젝트 URL 형식과 일치. 오타로 형식이 깨진 흔적 없음 |
| `SUPABASE_SECRET_KEY` 형식 | `sb_secret_` 접두어, 앞뒤 공백 없음 | 새 secret key 형식과 일치 (키가 유효한지는 연결이 돼야 확인 가능) |
| 일반 DNS | `supabase.co`, `supabase.com` 이름 확인됨 | 인터넷 연결과 DNS 서버 자체는 정상 |
| 프로젝트 호스트 DNS (`getaddrinfo`) | errno 11001 (호스트를 찾을 수 없음) | |
| 프로젝트 호스트 DNS (`nslookup`, 기본 DNS 서버 `kns.kornet.net`) | **Non-existent domain (NXDOMAIN)** | 시간 초과나 일시 오류가 아니라, **이 이름의 DNS 레코드가 존재하지 않는다**는 확정 응답 |
| 이력 | 2026-12-02 기준선, 2026-12-03 재확인 모두 같은 결과 | 일시적 장애가 아님 |

결론: 네트워크, 방화벽, 코드, `.env` 형식의 문제가 아닙니다. **`.env`에 적힌 project ref에 해당하는 Supabase 프로젝트가 존재하지 않습니다.**

가능한 원인 (가능성 높은 순)
1. 프로젝트가 삭제되었습니다. 실습 후 정리했거나, 오래 쓰지 않은 무료 프로젝트가 정리된 경우입니다.
2. 다른 계정이나 조직의 프로젝트 URL, 또는 다른 실습 자료의 URL을 복사했습니다. 형식은 맞지만 지금 존재하지 않는 ref입니다.
3. (가능성 낮음) 일시 중지(paused)된 프로젝트입니다. 이 경우 보통 DNS는 남아 있어서 NXDOMAIN이 나오지 않습니다.

해결 방안

| 안 | 절차 | 장점 | 주의 |
|---|---|---|---|
| A. 기존 프로젝트 확인 | Supabase 대시보드에서 프로젝트 목록을 확인합니다. 있으면 Settings의 API 화면에서 Project URL과 secret key를 다시 복사해 `.env`를 갱신합니다. paused 상태면 Restore합니다 | 가장 간단함 | 운영 데이터가 있는 프로젝트라면 사용하지 않음 (README: 별도 실습 프로젝트) |
| **B. 실습 전용 프로젝트 새로 생성 (권장)** | 새 프로젝트 생성 → SQL Editor에서 `supabase/schema.sql` 적용 → `.env`에 새 URL과 secret key 설정 → T5′·T6′ 실행 | 운영과 완전히 분리됨. README 절차와 같음. 실제 PostgreSQL·RLS 경로까지 검증됨 | DB 쓰기 테스트이므로 실행 승인이 필요함. `migrations/20261202_title_check.sql`은 D8에 따라 별도 승인 |
| C. 로컬 Supabase (CLI + Docker) | Docker Desktop 실행 → Supabase CLI 설치 → `supabase init` / `supabase start` → 출력된 로컬 URL과 secret key로 `.env.local` 같은 별도 설정을 만들어 실행 | 인터넷의 프로젝트가 필요 없음. 실제 PostgreSQL + PostgREST + RLS | 이미지 내려받기(수 GB) 필요. 현재 Docker 데몬이 꺼져 있고 CLI가 없음 |
| D. 대역 DB 기준만 유지 | 지금처럼 `backend/testing/fake_postgrest.py` 사용 | 즉시 가능 | 실제 DB 미검증. 완료 조건을 충족하지 못함 |

어느 안이든 연결이 되면 다음 순서로 확인합니다. 그 결과를 리팩토링 전 기준값에 추가한 뒤에 리팩토링을 시작해야 전후 비교가 성립합니다.
1. 읽기 전용 조회로 연결을 확인합니다 (`GET /api/todos`).
2. 승인을 받은 뒤 T5′(`RUN_REAL_DB_TESTS=1 python -m pytest test_regression.py -k "test_db or reg006"`)를 실행합니다.
3. 이어서 T6′(`npx playwright test --project=e2e`)를 실행합니다.

### 9.7 Supabase 연결 재확인 (2026-12-03, 사용자가 중지된 프로젝트를 확인한 뒤)

읽기 전용 조회만 실행했습니다. 쓰기와 DDL은 실행하지 않았습니다.

| 확인 | 결과 | 해석 |
|---|---|---|
| 프로젝트 호스트 DNS | **OK**. Cloudflare IP 2개로 이름 확인됨 | NXDOMAIN 해소. 프로젝트가 다시 동작 중 |
| supabase-py로 `todos` 컬럼 조회 (`limit 0`) | **FAIL**: `PGRST205 Could not find the table 'public.todos' in the schema cache` | 연결과 secret key 인증은 정상입니다(키가 잘못되면 401이 나옴). 하지만 **`public.todos` 테이블이 없습니다** |
| 행 개수, `order(created_at, id)` 조회 | **FAIL** (같은 PGRST205) | 같은 원인 |
| Backend `GET /api/todos` (`Origin: http://localhost:5173`) | `500 {"detail": "Database error"}`, CORS 헤더 있음 | B06 수정대로 JSON 오류와 CORS 헤더가 나갑니다 (내부 메시지는 로그에만 남음) |

원인: 프로젝트는 복구되었지만 `supabase/schema.sql`이 적용되지 않았습니다. 새로 만든 프로젝트이거나, 다른 스키마로 복구된 상태입니다.

해결: Supabase 대시보드 SQL Editor에서 `supabase/schema.sql`을 실행합니다.
- 테이블을 만들고 RLS를 켭니다. 공개 정책은 만들지 않습니다.
- 테이블을 만든 뒤에도 PGRST205가 계속되면 `NOTIFY pgrst, 'reload schema';`를 실행해 스키마 캐시를 다시 읽게 합니다.
- 새 테이블에는 `todos_title_check` 제약이 `schema.sql` 안에 포함되어 있습니다. 따라서 `migrations/20261202_title_check.sql`은 실행하지 않습니다. 이미 있는 테이블에만 쓰는 파일이고, 같은 이름의 제약을 다시 추가하면 오류가 납니다.
- 이 작업은 DB 구조를 바꾸는 쓰기 작업이므로 사용자가 직접 실행하거나 승인해야 합니다.

### 9.8 기준 상태 재확인 (2026-12-03, Git 등록 이후)

#### Git
| 확인 | 결과 |
|---|---|
| 저장소 여부 | **Git 저장소임**. `git init -b main`, `origin` = `https://github.com/gje9595-collab/withAI.git` |
| 커밋 | **없음** (`HEAD` 없음). 원격 `origin/main`에는 `README.md`만 있는 `Initial commit` 1개 |
| 기준 상태 보존 방법 | 커밋이 없어 Git으로는 되돌릴 수 없습니다. 그래서 §9.2의 **파일 백업을 기준으로 유지**합니다. 첫 커밋을 만들면 그 커밋을 기준으로 바꿀 수 있습니다 (커밋·푸시는 사용자 승인 후) |

#### 소스 미변경 확인과 라인 수
- `sha256sum -c backup/refactoring-baseline-2026-12-03/SHA256SUMS`: 15개 파일 모두 OK. 변경 대상과 테스트 파일 모두 기준과 같습니다.
- 라인 수는 §9.3과 같습니다. `main.py`는 141줄(빈 줄 제외 102줄), `src.jsx`는 106줄(빈 줄 제외 95줄).
- `/openapi.json`: 소스가 바뀌지 않았으므로 §9.4에 저장한 파일을 기준으로 그대로 씁니다.

#### 테스트 재실행
| # | 결과 | 비고 |
|---|---|---|
| T1 pytest | **45 PASS, 3 SKIP** | §9.5와 같음 |
| T2 Playwright `integration` | **8 PASS** | §9.5와 같음 |
| T3, T5, T6 (로컬 대역 DB) | §9.5 결과 유지 | 소스와 테스트 해시가 같아 다시 실행하지 않음 |
| T5′, T6′ (실습용 Supabase) | **SKIP (미실행)** | 아래 권한 문제로 읽기부터 실패 |

#### Supabase 연결 상태 변화와 원인

| 시점 | 증상 | 원인 | 상태 |
|---|---|---|---|
| §9.6 | DNS NXDOMAIN | 프로젝트 중지 | **해결** (사용자가 프로젝트 재개) |
| §9.7 | `PGRST205` 테이블 없음 | `schema.sql` 미적용 | **해결** (테이블 생성됨, Data API에 `/todos` 노출 확인) |
| 지금 | `403`, `42501 permission denied for table todos` | 키는 `service_role`로 정상 인증됩니다. 하지만 이 역할에 **`public.todos`에 대한 테이블 권한(GRANT)이 없습니다**. RLS와는 다른 문제입니다. `service_role`은 RLS를 우회하지만, 테이블 권한은 따로 필요합니다. 새 테이블에 Data API 역할 권한을 자동으로 주지 않도록 설정된 프로젝트에서 SQL로 테이블을 만들면 이렇게 됩니다 | **미해결** |

해결 방안: SQL Editor에서 아래 문장을 실행합니다. 서버 전용 키의 역할에만 이 테이블의 CRUD 권한을 줍니다.

```sql
GRANT SELECT, INSERT, UPDATE, DELETE ON public.todos TO service_role;
```

- `anon`, `authenticated`에는 권한을 주지 않습니다 (README: 브라우저에 키를 전달하지 않고 공개 정책을 만들지 않음).
- `id`는 `gen_random_uuid()` 기본값을 쓰므로 시퀀스 권한은 필요 없습니다.
- 이 문장을 `supabase/schema.sql`에 포함할지는 리팩토링과 별개의 DB 변경이므로, 승인 후에 결정합니다.

다음 순서
1. 위 GRANT를 적용합니다.
2. 읽기 전용 조회로 확인합니다.
3. 승인을 받은 뒤 T5′와 T6′를 실행해 실제 DB 기준값을 기록합니다.
4. 그 뒤에 리팩토링을 시작합니다.

### 9.9 실습용 Supabase 기준값 (2026-12-03, GRANT 적용 이후)

사용자가 `GRANT SELECT, INSERT, UPDATE, DELETE ON public.todos TO service_role;`을 적용한 뒤 실행했습니다.

#### 연결 확인 (읽기 전용)
| 확인 | 결과 |
|---|---|
| `todos` 조회 (`service_role`) | **OK**. 테스트 전 행 수 0 |
| 테이블 정의 (PostgREST가 공개하는 정의) | `id uuid default gen_random_uuid()`, `title text`, `completed boolean default false`, `created_at timestamptz default now()`, 4개 모두 NOT NULL. 계약과 일치 |

#### 테스트 결과
| # | 테스트 | 결과 | 비고 |
|---|---|---|---|
| T1′ | `RUN_REAL_DB_TESTS=1 python -m pytest -v` (전체 48개) | **47 PASS, 1 FAIL**, SKIP 0 | FAIL은 아래 B05(DB) |
| T5′ | `test_reg001_005_crud_against_test_db` (REG-001~005), `test_reg006_data_survives_backend_restart` (REG-006) | **2 PASS** | 실제 DB에서 등록·조회·제목 수정·완료 변경·삭제, 서버 재시작 후 유지 확인 |
| T6′ | Playwright `e2e` (재테스트 B03, 회귀 REG-001~007) | **8 PASS, 1 SKIP** | SKIP은 `화면에서 제목을 수정한다` (`test.fixme`, 제목 수정 UI 없음, REG-003은 API 수준으로 검증) |
| – | `test_b05_db_rejects_blank_title` (B05 DB 제약) | **FAIL**: `DID NOT RAISE APIError` | 아래 참고 |

**B05(DB) FAIL 원인**
- 실제 테이블에 `todos_title_check` 제약이 없습니다. 그래서 DB가 공백 제목 `"   "`을 그대로 저장했습니다.
- 테이블 정의가 원본 압축 파일의 `schema.sql`(제약 없음)과 같습니다. 제약이 포함된 현재 `schema.sql`이 아니라 원본 스키마로 만들어진 것으로 보입니다.
- 이 상태는 fix-plan D8의 결정과 같습니다. B05의 DB 부분은 마이그레이션 파일만 작성하고 별도 승인 전까지 적용하지 않기로 했습니다.
- 이 테스트가 넣은 공백 제목 행은 테스트의 `finally`에서 지워졌습니다 (아래 정리 확인).
- 이 FAIL은 **회귀가 아닙니다**.
  - API 계층은 공백 제목을 422로 막고 있습니다(B01·B04 PASS).
  - REG-001~007에도 해당하지 않습니다.
  - 다만 `migrations/20261202_title_check.sql`을 적용하기 전까지는 계속 FAIL입니다.
- 해결: D8 승인을 받은 뒤 SQL Editor에서 `supabase/migrations/20261202_title_check.sql`을 실행합니다.
  - 테이블이 비어 있으므로 1)의 불량 행 확인은 0건이 나옵니다.
  - 3)의 `NOT VALID` 추가와 4)의 `VALIDATE`를 모두 바로 실행할 수 있습니다.

#### 테스트 데이터 정리
- 테스트 전 행 0개의 id 목록을 저장해 두고, 모든 테스트가 끝난 뒤 비교했습니다. 결과는 **행 0개로 같은 상태**입니다.
- 테스트 접두어가 붙은 행과 공백 제목 행은 남지 않았습니다.

#### 필수 테스트 판정 (§1 갱신)
| 구분 | 메모리·API 대역 | 로컬 대역 DB | 실습용 Supabase |
|---|---|---|---|
| 재테스트 B01·B02 | PASS | – | PASS (T1′에 포함) |
| 재테스트 B03 | PASS | PASS | **PASS** |
| 회귀 REG-001~005 | PASS | PASS | **PASS** |
| 회귀 REG-006 | – | PASS | **PASS** |
| 회귀 REG-007 | – | PASS | **PASS** |

**STEP 7~8 필수 테스트(B01~B03, REG-001~007)는 실제 DB까지 모두 PASS입니다.** 미실행 항목이 해소되었습니다.
- 예외 1: REG-003의 UI 조작 테스트는 기능이 없어 SKIP입니다. API 수준으로 검증했습니다.
- 예외 2: 필수 범위 밖의 B05(DB) 1건이 FAIL입니다 (D8 미적용).

리팩토링 전후 비교의 기준값은 다음과 같습니다.
- T1′: 47 PASS / 1 FAIL(B05 DB)
- T2: 8 PASS
- T5′: 2 PASS
- T6′: 8 PASS / 1 SKIP

리팩토링 후에도 B05(DB)만 FAIL이고 나머지가 같으면 "변화 없음"으로 판정합니다. 리팩토링 전에 D8 마이그레이션을 적용하는 경우에는 기준값을 다시 측정합니다.

### 9.10 Git 이력으로 기준 전환 (2026-12-03)

- 원격 `origin/main`(`Initial commit`) 위에 브랜치 `day2/legacy-v1`을 만들어 커밋했습니다. 기존 이력은 다시 쓰지 않았고, Push는 하지 않았습니다.
- 원본 코드는 `chore: legacy-v1 원본 코드 추가` 커밋에 있습니다. 버그 수정, 테스트, 문서는 그 뒤에 단위별로 커밋했습니다.
- 리팩토링 전 기준점은 필수 검증을 통과한 마지막 커밋에 붙이는 태그 `day2-am`입니다. 리팩토링 diff는 `git diff day2-am`으로 확인합니다.
- §9.2의 파일 백업(`backup/`)은 해시 비교용 증거로 함께 커밋해 둡니다.

---

## 10. 리팩토링 결과 (2026-12-03, 사용자 승인 후 구현)

승인 범위: §3.3 Backend 안 B (Repository + 모듈 분리), §4 Frontend 안 A+B (`api.js` + 항목 요청 공통 함수).
제외 범위: Service 계층, 테스트 헬퍼 정리.

### 10.1 변경 내용

| 파일 | 변경 | 내용 |
|---|---|---|
| `backend/main.py` | 수정 | 앱 조립과 라우트 4개만 남김. `found_or_404()`로 PATCH·DELETE의 "0행이면 404" 중복 제거 (B-D1). 테스트가 쓰는 이름(`app`, `repo`, `get`, `create`, `Create`, `Patch`) 유지 |
| `backend/settings.py` | 신규 | `load_dotenv()`, `REQUIRED_ENV`, `CORS_ORIGINS`, `lifespan` |
| `backend/errors.py` | 신규 | 예외→JSON 미들웨어, 503·500 핸들러, `install_error_handlers(app)`. CORS보다 먼저 호출해야 한다는 규칙을 문서화 (RK1) |
| `backend/schemas.py` | 신규 | `Title`, `Create`, `Patch`, `Todo`, `DeleteResult` (코드 그대로 이동) |
| `backend/repository.py` | 신규 | `TodoRepository(table)`: `list/create/update/delete`. 행 또는 `None`만 반환하고 HTTP 예외는 던지지 않음 (B-D2) |
| `frontend/api.js` | 신규 | `ApiError`, `errorMessage`, `request`(코드 그대로 이동) + `todoApi.list/create/update/remove` (F-D1, F-D3) |
| `frontend/src.jsx` | 수정 | `todoApi`만 사용. `toggle`·`remove`의 공통 뼈대를 `runForItem(t, action, onNotFound)`로 통합. 404 문구를 상수로 둠 (F-D2) |

바꾸지 않은 것: 테스트 파일 전부, `conftest.py`, `playwright.config.js`, `package.json`, `index.html`, `.env`, `supabase/`.
- 확인 방법: `sha256sum -c backup/refactoring-baseline-2026-12-03/SHA256SUMS`
- 결과: `main.py`, `src.jsx` 2개만 다르고 나머지 13개는 OK입니다.

### 10.2 코드 규모

| 구분 | 리팩토링 전 (전체 줄 / 빈 줄 제외) | 리팩토링 후 (전체 줄 / 빈 줄 제외) |
|---|---|---|
| Backend | `main.py` 141 / 102 | `main.py` 67 / 48, `settings.py` 25 / 19, `errors.py` 40 / 29, `schemas.py` 39 / 28, `repository.py` 27 / 18 → 합계 198 / 142 |
| Frontend | `src.jsx` 106 / 95 | `src.jsx` 81 / 72, `api.js` 36 / 31 → 합계 117 / 103 |

- 전체 줄 수는 늘었습니다. 모듈별 import, 모듈 설명 주석, `install_error_handlers`의 순서 규칙 설명 때문입니다.
- `main.py`는 141줄에서 67줄로, `src.jsx`는 106줄에서 81줄로 줄었습니다.
- 대신 각 파일이 하나의 책임만 갖게 되었습니다.

### 10.3 테스트 결과 비교 (같은 테스트, 같은 기대값)

| # | 테스트 | 리팩토링 전 (`day2-am`) | 리팩토링 후 | 판정 |
|---|---|---|---|---|
| T1 | pytest (메모리 대역) | 45 PASS / 3 SKIP | 45 PASS / 3 SKIP | 같음 |
| T2 | Playwright `integration` (API 대역) | 8 PASS | 8 PASS | 같음 |
| T3 | `vite build` | 성공, 225.86 kB | 성공, 225.91 kB (`api.js` 모듈 분리로 +0.05 kB) | 같음 |
| T4 | `/openapi.json` | 기준 파일 | **바이트 단위로 같음** | 같음 |
| T5 | realdb pytest (로컬 대역 DB) | 2 PASS | 2 PASS | 같음 |
| T6 | Playwright `e2e` (로컬 대역 DB) | 8 PASS / 1 SKIP | 8 PASS / 1 SKIP | 같음 |
| T1′ | pytest 전체 (실습용 Supabase) | 47 PASS / 1 FAIL | 47 PASS / 1 FAIL | 같음 |
| T5′ | REG-001~006 (실습용 Supabase) | 2 PASS | 2 PASS | 같음 |
| T6′ | Playwright `e2e` (실습용 Supabase) | 8 PASS / 1 SKIP | 8 PASS / 1 SKIP | 같음 |

- FAIL 1건(T1′): `test_b05_db_rejects_blank_title`. 리팩토링 전부터 있던 FAIL이고 원인은 DB 제약 미적용입니다 (§10.6). 리팩토링과는 관계없습니다.
- SKIP 1건(T6, T6′): `화면에서 제목을 수정한다` (`test.fixme`). 화면에 제목 수정 기능이 없습니다.
- 테스트 데이터: 실제 DB는 테스트 전후 모두 0행입니다. 로컬 대역 DB에는 미리 넣어 둔 행만 남았습니다.

### 10.4 계약·기능 유지 확인
- API 계약: `/openapi.json`이 리팩토링 전과 같습니다. 경로, 메서드, 요청·응답 스키마, 컴포넌트 이름이 모두 그대로입니다.
- 오류 응답: B06 테스트 6개가 통과했습니다. 503·500 JSON 응답과 CORS 헤더가 유지되어, 미들웨어 등록 순서가 지켜졌음을 확인했습니다 (RK1).
- 화면 동작: B03(토글 갱신), B07(오류 표시, 입력 유지), B11(중복 제출, 늦은 응답)이 통과했고 E2E 회귀(REG-001~007)도 통과했습니다.
- 한 가지 내부 변화가 있습니다. 오류 로그의 logger 이름이 `main`에서 `errors`로 바뀌었습니다. 응답에는 영향이 없습니다.

### 10.5 위험 대응 결과
| # | 위험 | 결과 |
|---|---|---|
| RK1 | 미들웨어 순서 | `install_error_handlers` 호출을 CORS 등록 앞에 고정하고 docstring에 규칙을 기록. B06 PASS |
| RK2 | 테스트가 쓰는 이름 | 모두 유지. 테스트 파일 수정 없이 T1 PASS |
| RK3 | OpenAPI 컴포넌트 이름 | 바뀌지 않음 (T4) |
| RK4 | 순환 import | 하위 모듈은 `main`을 import하지 않음 |
| RK5 | 요청 형식 | URL, 메서드, 헤더, 본문이 같음. B03 PATCH 본문 단언과 API 대역 URL 패턴으로 확인 |
| RK6 | B11 동작 | `remove`의 "요청 → 재조회" 순서 유지. B11 테스트 2개 PASS |
| RK7 | 실제 DB 미검증 | 해소. 실습용 Supabase로 전후 비교 완료 |
| RK8 | 되돌리기 | Git 태그 `day2-am`이 리팩토링 전 기준. `git diff day2-am`으로 변경 확인 가능 |

### 10.6 B05 DB 제약 마이그레이션 (사용자 실행 필요)
- 마이그레이션 적용은 승인되었습니다.
- 하지만 이 작업 환경의 `service_role` secret key로는 PostgREST의 데이터 조작만 할 수 있습니다. DDL(`ALTER TABLE`)은 실행할 수 없습니다. DB 비밀번호, Supabase 관리 토큰, CLI도 없습니다.
- Supabase SQL Editor에서 아래 문장을 실행해야 합니다. `migrations/20261202_title_check.sql`의 1)·3)·4)단계에 해당하며, 테이블이 비어 있으므로 2)단계 정리는 필요 없습니다.

```sql
-- 1) 불량 행 확인 (0건이어야 함)
SELECT id, title FROM public.todos
WHERE title !~ '\S' OR char_length(title) > 200 OR title ~ '^\s|\s$';
-- 3) 제약 추가
ALTER TABLE public.todos
  ADD CONSTRAINT todos_title_check
  CHECK (title ~ '\S' AND char_length(title) <= 200) NOT VALID;
-- 4) 기존 행까지 검사
ALTER TABLE public.todos VALIDATE CONSTRAINT todos_title_check;
```

적용한 뒤 `RUN_REAL_DB_TESTS=1 python -m pytest test_bug_repro.py -k b05_db`가 PASS여야 합니다. 그때까지 B05(DB)는 **FAIL(미적용)** 상태입니다.

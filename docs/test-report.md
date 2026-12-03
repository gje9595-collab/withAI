# legacy-v1 버그 수정 전/후 테스트 결과

- 실행일: 2026-12-03 (재실행. 처음 실행한 날짜는 2026-12-02)
- 대상 버그: B01, B02, B03 (P1, README에 적힌 의도된 결함)
- 기준 문서: [fix-plan.md](fix-plan.md), [bug-report.md](bug-report.md), [baseline-test-report.md](baseline-test-report.md)
- 사용한 테스트: STEP 5에서 만든 테스트를 **수정하지 않고** 그대로 실행

## 1. 요약

| 버그 | 테스트 | 수정 전 | 수정 후 |
|---|---|---|---|
| B01 | 공백 제목 등록 시 HTTP 422 | **FAIL** (`201`) | **PASS** (`422`) |
| B02 | 없는 UUID 수정 시 HTTP 404 | **FAIL** (`200`) | **PASS** (`404`) |
| B03 | 완료 체크 후 화면 즉시 반영 (Playwright, API 대역) | **FAIL** (2개 중 2개) | **PASS** (2개 중 2개) |
| B03 | 완료 체크 후 화면 즉시 반영 (Playwright, 실제 Backend + DB) | SKIP | SKIP |

B01~B03을 확인하는 자동 테스트는 모두 수정 전에 실패하고 수정 후에 통과했습니다. 2026-12-02 결과와 같습니다. 실제 DB가 필요한 E2E 테스트는 DB에 연결할 수 없어 이번에도 실행하지 못했습니다 (§4).

## 2. 실행 방법

### 2.1 수정 전 / 수정 후 코드

| 구분 | 애플리케이션 코드 | 테스트 코드 |
|---|---|---|
| 수정 전 | 원본 압축 파일 `legacy-v1.zip`을 임시 폴더에 풀어서 사용 (`backend/main.py`, `frontend/src.jsx`, `frontend/index.html`) | 현재 저장소의 테스트 파일을 그대로 복사 |
| 수정 후 | 현재 저장소 (`backend/main.py`, `frontend/src.jsx`) | 현재 저장소 |

- 두 경우 모두 **같은 테스트 파일과 같은 기대값**을 사용했습니다. 테스트 파일은 `backend/test_main.py`, `backend/conftest.py`, `frontend/e2e/`, `frontend/playwright.config.js`입니다.
- 수정 전 Frontend 실행에는 현재 `package.json`과 `node_modules`를 썼습니다. 이 `package.json`은 원본에 Playwright `devDependencies`와 테스트 스크립트만 추가한 파일입니다. 애플리케이션 의존성(react, react-dom, vite)은 원본과 같습니다.
- 저장소가 git으로 관리되지 않아 원본 압축 파일을 수정 전 기준으로 삼았습니다.
- Playwright 설정은 이미 떠 있는 서버를 재사용합니다(`reuseExistingServer: true`). 그래서 각 실행 전에 포트 5173과 8000이 비어 있는지 확인했습니다. 수정 후 실행이 수정 전 서버를 재사용하는 일을 막기 위해서입니다.

### 2.2 명령

```bash
# B01, B02 (backend/)
python -m pytest -p no:cacheprovider -v test_main.py::test_blank_title test_main.py::test_missing_update

# B03 (frontend/)
npx playwright test --project=integration -g "B03"
```

### 2.3 실행 환경

Python 3.12.7, fastapi 0.139.2, pydantic 2.12.5, pytest 9.2.0, Node 24.18.0, Playwright 1.65.2 (Chromium).

## 3. 상세 결과

### 3.1 Backend: pytest (수준: Integration, TestClient + 메모리 DB 대역)

| 버그 | 테스트 | 요청 | 기대값 | 수정 전 | 수정 후 |
|---|---|---|---|---|---|
| B01 | `test_main.py::test_blank_title` | `POST /api/todos` `{"title": "   "}` | `422` | **FAIL**: `assert 201 == 422` | **PASS** |
| B02 | `test_main.py::test_missing_update` | `PATCH /api/todos/00000000-0000-0000-0000-000000000000` `{"title": "수정 테스트"}` | `404` | **FAIL**: `assert 200 == 404` | **PASS** |

실행 결과 요약: 수정 전 `2 failed`, 수정 후 `2 passed`

- 수정 전 실패 원인
  - B01: `Create.title`에 공백 검증이 없었습니다 (원본 `main.py` 15-16행).
  - B02: 수정된 행이 0개여도 `{'ok': True}`를 반환했습니다 (원본 `main.py` 31행).
- 수정 내용
  - B01: 공용 `Title` 타입을 추가했습니다. 앞뒤 공백을 제거한 뒤 1~200자인지 검사합니다.
  - B02: 수정된 행이 없으면 `HTTPException(404)`를 던집니다.

### 3.2 Frontend: Playwright (수준: Integration, 실제 브라우저 + 실제 React 앱 + API 대역)

파일: `frontend/e2e/bug-repro.spec.js`, describe `B03 완료 토글 후 화면 갱신`

| 테스트 | 기대값 | 수정 전 | 수정 후 |
|---|---|---|---|
| `[B03] 체크박스를 클릭하면 새로고침 없이 완료 표시로 바뀐다` | PATCH 응답 후 체크박스가 `checked` | **FAIL**: `toBeChecked()`에서 Expected `checked`, Received `unchecked` (5초 대기) | **PASS** (1.9s) |
| `[B03] 두 번 클릭하면 완료가 해제된다` | PATCH 본문이 `[{completed:true}, {completed:false}]` | **FAIL**: 두 번째 요청도 `{"completed": true}` | **PASS** (1.4s) |

실행 결과 요약: 수정 전 `2 failed`, 수정 후 `2 passed`

- 수정 전 실패 원인: `toggle()`이 PATCH만 보내고 화면 상태(`items`)를 갱신하지 않았습니다 (원본 `src.jsx` 8행, `/* BUG: UI state not refreshed */`). 그래서 두 번째 클릭도 예전 상태인 `completed:false`를 기준으로 `true`를 다시 보냈습니다.
- 수정 내용: PATCH 응답으로 받은 `Todo` 행으로 해당 항목을 교체합니다.

## 4. SKIP 항목

| 테스트 | 상태 | 이유 |
|---|---|---|
| `frontend/e2e/todo.spec.js` (`--project=e2e`) 중 B03 관련 3개: `완료 체크박스 클릭 시 completed=true가 저장된다`, `완료 상태가 새로고침 없이 즉시 화면에 반영된다`, `새로고침 후에도 완료 상태가 유지된다` | **SKIP** (수정 전·후 모두) | 실제 Backend와 Supabase가 필요합니다. 2026-12-03에 다시 확인했지만 `backend/.env`에 있는 Supabase 호스트의 DNS 조회가 실패했습니다(`getaddrinfo` errno 11001). 같은 시점에 `supabase.com`은 정상적으로 조회되어 네트워크 문제는 아닙니다. [baseline-test-report.md](baseline-test-report.md)의 DB-2와 같은 상태입니다. 프로젝트가 삭제되었거나 project ref가 잘못된 것으로 추정됩니다 |
| B01·B02를 실제 DB로 확인 (`RUN_REAL_DB_TESTS=1`) | **SKIP** | 위와 같은 이유입니다. B01·B02 결과는 메모리 DB 대역 기준입니다 |

실제 DB로 확인하려면 먼저 테스트용 Supabase 프로젝트를 준비하고 `.env`를 갱신해야 합니다. 그 뒤 `npx playwright test --project=e2e`로 실행합니다. 이 테스트는 DB에 쓰기 작업을 하므로 별도 승인이 필요합니다 (fix-plan D8, K1).

## 5. 결론

- B01, B02: 같은 테스트에서 수정 전 **FAIL**, 수정 후 **PASS**입니다. 기대값은 바꾸지 않았습니다.
- B03: Playwright 통합 테스트 2개가 수정 전 **FAIL**, 수정 후 **PASS**입니다.
- 2026-12-02에 처음 실행한 결과와 판정이 모두 같습니다.
- 남은 확인: 실제 DB와 함께 도는 E2E(B03의 화면–DB 일관성, 새로고침 후 유지)는 DB를 준비한 뒤 실행해야 합니다. 그 전까지 B03은 "API 대역 기준 통과"로만 판단합니다.
  - 2026-12-03 보충: §6에서 로컬 대역 DB로 이 E2E를 실행해 PASS를 확인했습니다. 실제 Supabase로는 아직 실행하지 못했습니다.

---

## 6. 회귀 테스트 (REG-001~007)

- 실행일: 2026-12-03
- 목적: 버그 수정 뒤에도 기존 기능(등록, 조회, 수정, 완료 변경, 삭제, 데이터 유지, 화면–DB 일치)이 그대로인지 확인
- 기준: DAY2 STEP 4의 REG-001~007, [fix-plan.md](fix-plan.md) §5 (R1~R17)
- 원칙
  - 소스 코드(`backend/main.py`, `frontend/src.jsx`)는 수정하지 않았습니다.
  - 기존 테스트 파일과 기대값, `playwright.config.js`, `backend/.env`도 수정하지 않았습니다.
  - 부족한 테스트는 새 파일로만 추가했습니다 (§6.5).

### 6.1 요약

| ID | 검증 항목 | 결과 | 판정 근거 | 비고 |
|---|---|---|---|---|
| REG-001 | 정상 등록 | **PASS** | 메모리 대역, 로컬 대역 DB, E2E 모두 PASS | |
| REG-002 | 목록 조회 | **PASS** | 메모리 대역, 로컬 대역 DB, E2E 모두 PASS | `created_at` 오름차순, 4개 필드 확인 |
| REG-003 | 제목 수정 | **PASS** (API 수준) | 메모리 대역, 로컬 대역 DB, E2E(API로 수정한 뒤 화면 확인) PASS | 화면에 제목 수정 기능이 없어 UI 조작 테스트는 **SKIP** (§6.4) |
| REG-004 | 완료 상태 변경 | **PASS** | 메모리 대역(true↔false), 로컬 대역 DB, E2E PASS | `title` 없는 PATCH가 422로 막히지 않음을 확인 |
| REG-005 | 삭제 (해당 항목만) | **PASS** | 메모리 대역, 로컬 대역 DB, E2E(3개 중 가운데 삭제) PASS | |
| REG-006 | 서버 재시작 후 데이터 유지 | **PASS** (로컬 대역 DB 기준) | Backend 프로세스를 종료하고 다시 띄운 뒤 같은 행 조회 | 실제 Supabase로는 **SKIP** (§6.4) |
| REG-007 | 새로고침 후 DB와 UI 일치 | **PASS** (로컬 대역 DB 기준) | 화면에서 토글·삭제하고 API로 제목을 바꾼 뒤 새로고침하면 화면 순서·제목·체크 상태가 DB와 같음 | 실제 Supabase로는 **SKIP** (§6.4) |

FAIL은 없습니다. 다만 REG-006과 REG-007은 실제 PostgreSQL/Supabase가 아니라 로컬 대역 DB 기준의 PASS입니다. 실제 Supabase 기준 확인은 테스트용 프로젝트를 준비한 뒤 같은 명령으로 다시 실행해야 합니다 (§6.6).

### 6.2 테스트 환경

| 구분 | 대상 | 사용 여부 |
|---|---|---|
| 메모리 대역 | `backend/conftest.py`의 `FakeTable` (Backend 프로세스 안에서 동작) | 사용 |
| 실습용 Supabase | `backend/.env`의 프로젝트 | **사용 불가**. 2026-12-03에도 호스트 DNS 조회가 실패했습니다(`getaddrinfo` errno 11001). 같은 시점에 `supabase.com`은 정상적으로 조회됨 |
| 로컬 대역 DB (이번에 추가) | `backend/testing/fake_postgrest.py`. Supabase REST(PostgREST)의 `todos` 테이블처럼 응답하는 HTTP 서버이고 데이터는 JSON 파일에 저장 | 사용. `127.0.0.1:54321`에서만 연결을 받으며 운영 DB와 분리됨 |
| 로컬 PostgreSQL (Docker) | – | **사용 불가**. Docker는 설치되어 있지만 데몬이 꺼져 있음. Supabase CLI도 없음 |

로컬 대역 DB를 쓸 때는 `.env`를 바꾸지 않았습니다. 대신 실행할 때만 환경변수로 연결 대상을 바꿨습니다(`SUPABASE_URL=http://127.0.0.1:54321`). `load_dotenv()`는 이미 설정된 환경변수를 덮어쓰지 않습니다. 따라서 Backend는 실제 `main.py` 코드 그대로 supabase-py 클라이언트를 거쳐 HTTP로 대역 DB에 접속합니다.

### 6.3 실행 순서와 결과

지시대로 단위·통합 테스트를 먼저 실행했고, 모두 통과한 뒤 E2E를 실행했습니다.

| 단계 | 수준 | 명령 | 결과 |
|---|---|---|---|
| 1 | Unit + Integration (메모리 대역) | `cd backend && python -m pytest -p no:cacheprovider -v` | **45 passed, 3 skipped**. SKIP 3개는 테스트 DB가 필요한 `realdb` 테스트이며 기본 실행에서는 의도적으로 제외됨 |
| 2 | Integration (브라우저 + API 대역) | `cd frontend && npx playwright test --project=integration` | **8 passed** (B03, B07, B11) |
| 3 | 빌드 (R13) | `npx vite build` (출력은 임시 폴더) | **성공**, `index.js` 225.86 kB |
| 4 | Integration-DB (로컬 대역 DB) | `SUPABASE_URL=http://127.0.0.1:54321 SUPABASE_SECRET_KEY=local-test-only RUN_REAL_DB_TESTS=1 python -m pytest test_regression.py -k "test_db or reg006"` | **2 passed** |
| 5 | E2E (실제 브라우저 + 실제 Backend + 로컬 대역 DB) | `SUPABASE_URL=... SUPABASE_SECRET_KEY=... npx playwright test --project=e2e` | **8 passed, 1 skipped** |
| – | Integration-DB / E2E (실습용 Supabase) | 위 4·5단계를 `.env` 설정으로 실행 | **SKIP**: DNS 조회 실패 |

#### 단계별 REG 대응

| REG | 1단계: pytest (메모리 대역) | 4단계: pytest (로컬 대역 DB) | 5단계: Playwright E2E |
|---|---|---|---|
| REG-001 | `test_main.py::test_create_todo` (기존), `test_regression.py::test_reg001_create_returns_todo_and_persists` (추가): PASS | `test_reg001_005_crud_against_test_db`: PASS | `todo.spec.js` `정상적인 ToDo 등록` (기존): PASS |
| REG-002 | `test_main.py::test_get_todos` (기존), `test_reg002_list_returns_saved_rows_in_created_order` (추가): PASS | 위와 같음: PASS | 등록·삭제 시나리오의 새로고침 확인 (기존): PASS |
| REG-003 | `test_bug_repro.py::test_r4_patch_existing[body1]` (기존), `test_reg003_patch_title_updates_only_target` (추가): PASS | 위와 같음: PASS | `API로 수정한 제목이 새로고침 후 화면에 표시된다` (기존): PASS / `화면에서 제목을 수정한다`: SKIP |
| REG-004 | `test_r4_patch_existing[body0]` (기존), `test_reg004_toggle_completed_both_ways` (추가): PASS | 위와 같음: PASS | `완료 처리` 3개 (기존): PASS |
| REG-005 | `test_r5_delete_existing`, `test_r6_delete_missing` (기존), `test_reg005_delete_removes_only_target` (추가): PASS | 위와 같음: PASS | `ToDo 삭제` (기존), `[REG-005] 삭제하면 해당 항목만 지워진다` (추가): PASS |
| REG-006 | 해당 없음 (메모리 대역은 프로세스와 함께 사라짐) | `test_reg006_data_survives_backend_restart` (추가): PASS | – |
| REG-007 | 해당 없음 | – | `새로고침 후에도 완료 상태가 유지된다` (기존), `[REG-007] 새로고침 후 화면이 DB 상태와 일치한다` (추가): PASS |

### 6.4 SKIP 항목과 제한 사항

| 항목 | 상태 | 이유 |
|---|---|---|
| 실습용 Supabase로 4·5단계 실행 | **SKIP** | `backend/.env` 호스트의 DNS 조회 실패 (§4와 같은 원인). 프로젝트가 삭제되었거나 project ref가 잘못된 것으로 추정됩니다 |
| REG-003 화면에서 제목 수정 (`todo.spec.js` `test.fixme`) | **SKIP** | 현재 UI에 제목 수정 수단(편집 버튼, 입력창)이 없습니다. 이 기능은 fix-plan §7의 범위 밖이라 임의로 구현하지 않았습니다. 대신 `PATCH /api/todos/{id} {title}`를 API 수준에서 검증했고, 수정 결과가 새로고침 뒤 화면에 표시되는지도 확인했습니다 |
| `test_bug_repro.py::test_b05_db_rejects_blank_title` (realdb) | **미실행** | DB 제약(B05)을 확인하는 테스트입니다. 로컬 대역 DB로 실행하면 실제 PostgreSQL 제약이 아니라 대역의 흉내를 검사하게 됩니다. 그래서 4단계에서 `-k` 옵션으로 제외했습니다. 회귀 범위(REG)에도 속하지 않습니다 |

로컬 대역 DB 결과에는 다음 한계가 있습니다.
- 대역은 PostgREST의 일부 동작(`eq` 필터, `order`, `return=representation`)만 흉내 냅니다. PostgreSQL의 타입 변환, 트랜잭션, RLS, `now()` 정밀도는 확인하지 못합니다.
- REG-006은 "Backend 프로세스를 재시작해도 데이터가 Backend 밖(DB)에 남는가"를 확인한 것입니다. 실제 Supabase에 대한 영속성(README 절차, R17)은 별도 확인이 필요합니다.

### 6.5 추가한 파일

| 파일 | 내용 |
|---|---|
| `backend/test_regression.py` | REG-001~005 메모리 대역 테스트 5개. 테스트 DB용 `realdb` 테스트 2개(CRUD 전체, REG-006 서버 재시작). `realdb` 테스트는 `RUN_REAL_DB_TESTS=1`일 때만 실행됩니다 (기존 `conftest.py` 규칙) |
| `frontend/e2e/regression.todo.spec.js` | REG-005(해당 항목만 삭제), REG-007(새로고침 후 화면·DB 일치) E2E 2개. 파일 이름이 기존 e2e 프로젝트의 `testMatch`(`/todo\.spec\.js/`)에 맞아서 설정 변경 없이 실행됩니다 |
| `backend/testing/fake_postgrest.py` | 테스트 전용 로컬 대역 DB 서버 (§6.2) |

### 6.6 테스트 데이터 정리

- 모든 쓰기 테스트는 실행마다 고유한 접두어(`[REG-…]`, `[E2E-…]`)를 붙인 행만 만들고, 끝나면 그 행만 지웁니다.
- 확인 방법: 테스트 전에 대역 DB에 테스트와 무관한 행 1개를 미리 넣었습니다. 모든 테스트가 끝난 뒤 DB에 남은 행은 그 1개뿐이었고(같은 `id`), 접두어가 붙은 행은 0개였습니다.
- 대역 DB 서버는 종료했고, 데이터 파일은 임시 폴더에 두었다가 삭제했습니다.

실제 Supabase로 다시 확인하는 방법은 다음과 같습니다. 운영이 아닌 테스트용 프로젝트를 준비하고 `schema.sql`을 적용합니다. 그다음 `backend/.env`를 갱신하고 아래 명령을 실행합니다. 이 테스트들은 DB에 쓰기를 하므로 실행 전에 승인이 필요합니다 (fix-plan D8, K1).

```bash
cd backend && RUN_REAL_DB_TESTS=1 python -m pytest -v test_regression.py -k "test_db or reg006"
cd frontend && npx playwright test --project=e2e
```

### 6.7 결론

- REG-001~007은 메모리 대역과 로컬 대역 DB 기준으로 모두 **PASS**입니다. 실패한 테스트는 없습니다.
- 기존 재테스트(B01~B03)와 그 밖의 버그 재현 테스트도 회귀 실행에서 모두 통과했습니다 (pytest 45 passed, Playwright 통합 8 passed).
- 남은 일: 실제 Supabase로 REG-006·REG-007(그리고 §4의 B03 E2E)을 다시 실행해야 합니다. 그 전까지는 "대역 DB 기준 통과"로 판단합니다.

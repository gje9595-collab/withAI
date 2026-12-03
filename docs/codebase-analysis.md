# legacy-v1 코드베이스 분석

- 분석일: 2026-12-02
- 범위: `legacy-v1/` 전체 (소스 수정 없음)
- 검증: `backend`에서 `python -m pytest -p no:cacheprovider` 실행 (Python 3.12.7, FastAPI 0.139.2, Pydantic 2.12.5, supabase 2.34.1)

> README에 따르면 이 저장소는 **Supabase 실습용으로 결함을 의도적으로 넣은 레거시 ToDo 앱**입니다. 결함은 세 가지(B01, B02, B03)이고, 운영 배포는 금지되어 있습니다. 아래 분석에서는 의도된 결함과 그 밖의 구조적 위험을 나누어 표시합니다.

---

## 1. 전체 구조

```
legacy-v1/
├── README.md               실행 방법, 실습 규칙, 의도된 결함(B01~B03) 안내
├── .gitignore
├── backend/
│   ├── main.py             FastAPI 앱 전체 (37줄): 라우트, 모델, DB 연결
│   ├── test_main.py        pytest 테스트 2개 (Fake 저장소 사용)
│   ├── requirements.txt    버전 고정 없음
│   ├── .env.example        SUPABASE_URL, SUPABASE_SECRET_KEY
│   ├── .env                실제 키가 들어 있음 (주의)
│   └── .pytest_cache/      마지막 실행에서 테스트 2개 모두 실패한 기록
├── frontend/
│   ├── index.html          /src.jsx를 모듈로 불러옴
│   ├── src.jsx             React 앱 전체 (12줄, App 컴포넌트 1개)
│   └── package.json        react 19, react-dom 19, vite 6
└── supabase/
    └── schema.sql          todos 테이블 하나 + RLS 활성화
```

- 소스 파일 4개(`main.py`, `test_main.py`, `src.jsx`, `schema.sql`)로 이루어진 아주 작은 단일 기능 앱입니다.
- Git 저장소가 아닙니다. 변경 이력이 없습니다.
- `vite.config.*`, `package-lock.json`, `tsconfig`, 린터·포매터 설정 파일이 없습니다.

## 2. Frontend

### 2.1 디렉터리와 빌드

| 항목 | 현재 상태 |
|---|---|
| 진입점 | `index.html`에서 `/src.jsx` 로드 |
| 번들러 | Vite 6 (설정 파일 없음, 기본값 사용) |
| React 플러그인 | `@vitejs/plugin-react` 없음. JSX는 esbuild 기본 변환(`React.createElement`)으로 처리되어 `import React`가 꼭 필요함. Fast Refresh 미지원 |
| 의존성 분류 | `vite`가 `devDependencies`가 아니라 `dependencies`에 있음 |
| 스크립트 | `dev`, `build`만 있음. `test`, `lint` 없음 |

### 2.2 주요 컴포넌트

`App` 컴포넌트 하나에 모든 로직이 들어 있습니다 ([src.jsx](../frontend/src.jsx)).

| 요소 | 내용 |
|---|---|
| 상태 | `items` (할 일 목록), `title` (입력값) |
| `load()` | `GET /api/todos` 응답을 그대로 `items`에 저장 |
| `add(e)` | `POST` 요청 후 입력창을 비우고 `load()` 다시 호출 |
| `toggle(t)` | `PATCH {completed: !t.completed}` 요청. **이후 상태를 갱신하지 않음 (B03)** |
| `remove(t)` | `DELETE` 요청 후 `load()` 다시 호출 |
| 렌더링 | form(입력창 + "추가" 버튼), 항목마다 체크박스, 제목, "삭제" 버튼 |

컴포넌트 분리, 커스텀 훅, API 클라이언트 모듈, 라우팅, 스타일, 로딩 상태, 오류 표시가 모두 없습니다.

## 3. Backend

### 3.1 구성

[main.py](../backend/main.py) 파일 하나에 다음이 모두 들어 있습니다.

- 앱 생성, CORS 설정 (`http://localhost:5173`만 허용)
- `repo()`: Supabase 클라이언트를 만들고 `todos` 테이블 빌더를 반환 (`@lru_cache`)
- Pydantic 모델 `Create`, `Patch`
- 라우트 4개

계층 분리(router / service / repository), 설정 모듈, 로깅, 예외 핸들러가 없습니다.

### 3.2 API 구조

| 메서드 | 경로 | 요청 본문 | 성공 응답 | 실패 응답 |
|---|---|---|---|---|
| GET | `/api/todos` | – | 200, `created_at` 오름차순 배열 | 별도 처리 없음 (DB 오류 시 500) |
| POST | `/api/todos` | `{title: str}` | 201, 생성된 행 | `title` 누락이나 타입 오류 시 422. **빈 문자열과 공백만 있는 제목도 허용 (B01)** |
| PATCH | `/api/todos/{key}` | `{title?: str, completed?: bool}` | 200, 수정된 행 | 잘못된 UUID나 빈 patch는 422. **없는 id면 `200 {"ok": true}` 반환 (B02, 404가 맞음)** |
| DELETE | `/api/todos/{key}` | – | 200, `{"ok": true}` | 없는 id면 404 |

추가로 확인한 점:

- `response_model`이 선언되지 않아 응답 스키마가 코드로 보장되지 않습니다. PATCH는 상황에 따라 서로 다른 모양(행 또는 `{"ok": true}`)을 반환합니다.
- `Patch`는 `model_dump(exclude_none=True)`를 쓰기 때문에 `{"title": null}`이 무시됩니다. PATCH에서도 `title`이 빈 문자열인지 검증하지 않으므로 B01과 같은 문제가 수정 경로에도 있습니다.
- 존재하지 않는 리소스를 PATCH는 200, DELETE는 404로 처리해 동작이 서로 다릅니다.
- 인증과 인가가 없습니다. README에도 "로컬 실습 전용"이라고 적혀 있습니다.

## 4. Supabase 데이터베이스 연결 방식

```
React ──HTTP──▶ FastAPI ──supabase-py (PostgREST, HTTPS)──▶ Supabase Postgres
                 │
                 └─ SUPABASE_URL + SUPABASE_SECRET_KEY (backend/.env)
```

- **연결**: `python-dotenv`로 `.env`를 읽은 뒤 `create_client(SUPABASE_URL, SUPABASE_SECRET_KEY).table("todos")`를 호출합니다. 직접 SQL 연결(psycopg 등)이 아니라 Supabase REST(PostgREST)를 거칩니다.
- **키**: 서버 전용 secret key를 씁니다. 이 키는 RLS를 우회하므로, 브라우저는 Supabase에 직접 접근하지 않고 FastAPI가 유일한 통로가 됩니다. README의 "브라우저에 키를 전달하지 않는다"는 규칙과 맞습니다.
- **스키마**: [schema.sql](../supabase/schema.sql)
  - `todos(id uuid PK default gen_random_uuid(), title text not null, completed bool not null default false, created_at timestamptz not null default now())`
  - `ENABLE ROW LEVEL SECURITY`만 있고 정책은 없습니다. 따라서 anon/authenticated 역할로는 접근할 수 없고, secret key로만 접근할 수 있습니다. README도 "공개 정책을 만들지 않는다"고 명시합니다.
  - `updated_at`, `user_id`, 제목 길이나 빈 문자열을 막는 `CHECK` 제약, `created_at` 인덱스가 없습니다.
- **의존성 주입**: FastAPI `Depends(repo)`로 주입합니다. 테스트에서는 `app.dependency_overrides[repo]`로 바꿔 끼울 수 있게 되어 있습니다.
- **마이그레이션**: 마이그레이션 도구(Supabase CLI migrations, Alembic 등)가 없습니다. README는 `schema.sql`을 직접 적용하라고 안내합니다.

## 5. React ↔ FastAPI 데이터 전달

| 항목 | 현재 방식 |
|---|---|
| 전송 | 브라우저 `fetch`, JSON 본문, `Content-Type: application/json` |
| 주소 | `http://localhost:8000`을 코드 4곳에 하드코딩. 환경변수(`import.meta.env`)나 Vite proxy를 쓰지 않음 |
| CORS | 백엔드가 `http://localhost:5173`만 허용. 포트가 바뀌면 바로 실패 |
| 데이터 모양 | `{id, title, completed, created_at}` (DB 행 그대로). 공유 타입이나 스키마 정의 없음 |
| 상태 동기화 | 생성·삭제 후에는 전체 목록을 다시 조회. 토글 후에는 아무것도 하지 않음 (B03) |
| 오류 처리 | `res.ok`를 확인하지 않음. 응답이 실패하면 오류 객체가 `items`에 들어가 `items.map`에서 런타임 오류가 날 수 있음 |

**B03 재현 경로**: 체크박스는 `checked={t.completed}`로 제어되는 컴포넌트입니다. `toggle`이 서버만 수정하고 `items`를 갱신하지 않으므로 화면의 체크 상태는 바뀌지 않습니다. 새로고침하면 서버 값이 반영됩니다. 이 상태에서 다시 클릭하면 같은 값(`!t.completed`)을 또 보내게 되어, 화면과 DB가 계속 어긋납니다.

## 6. 기존 CRUD 기능

| 기능 | Frontend | Backend | 상태 |
|---|---|---|---|
| Create | 입력 후 "추가" | `POST /api/todos` | 동작함. 공백 제목도 저장됨 (B01) |
| Read | 첫 렌더링 시 목록 조회 | `GET /api/todos` | 동작함. 페이지네이션이나 필터 없음 |
| Update (완료 토글) | 체크박스 | `PATCH /api/todos/{id}` | 서버는 수정됨, UI는 반영되지 않음 (B03). 없는 id면 200 (B02) |
| Update (제목 수정) | **UI 없음** | `PATCH`에서 `title` 지원 | API만 존재 |
| Delete | "삭제" 버튼 | `DELETE /api/todos/{id}` | 정상 (없는 id면 404) |

## 7. 기존 테스트 코드

[test_main.py](../backend/test_main.py)에 백엔드 테스트 2개만 있고, 프런트엔드 테스트는 없습니다.

| 테스트 | 검증 내용 | 실행 결과 |
|---|---|---|
| `test_blank_title` | 공백 제목으로 POST하면 422 | **실패**: 201 반환 (B01) |
| `test_missing_update` | 없는 UUID로 PATCH하면 404 | **실패**: 200 반환 (B02) |

```
FAILED test_main.py::test_blank_title - AssertionError: assert 201 == 422
FAILED test_main.py::test_missing_update - AssertionError: assert 200 == 404
2 failed, 1 warning in 2.72s
```

README가 말한 대로 두 테스트 모두 의도적으로 실패하는 회귀 테스트입니다.

테스트 대역(`FakeTable`)의 한계:

- `insert`, `update`, `eq`, `execute`만 구현되어 있습니다. `select`, `order`, `delete`가 없어서 GET과 DELETE는 이 대역으로 테스트할 수 없습니다(`AttributeError` 발생).
- `update`는 항상 빈 결과를 돌려줍니다. "존재하는 행 수정" 같은 정상 경로를 테스트할 수 없습니다.
- 상태가 요청마다 새로 만들어집니다. 생성한 뒤 조회하는 흐름을 테스트할 수 없습니다.
- `dependency_overrides`를 모듈 import 시점에 전역으로 설정합니다. 테스트 파일이 늘어나면 서로 간섭할 수 있습니다.
- 정상 경로, 422 입력 검증, DELETE 404, CORS, 실제 DB 연동을 검증하는 테스트가 없습니다. README도 "실제 DB 영속성은 별도 확인"이라고 적고 있습니다.
- `pytest.ini`, `conftest.py`, 커버리지 설정, CI 구성이 없습니다.

## 8. 요구사항 및 API 명세 존재 여부

| 문서 | 존재 여부 | 비고 |
|---|---|---|
| 요구사항 정의서 | 없음 | README에 "DAY1과 같은 API 및 DB 계약"이라는 언급만 있고, DAY1 문서는 이 저장소에 없음 |
| API 명세 (OpenAPI 파일, Postman 컬렉션 등) | 없음 | FastAPI가 런타임에 `/docs`, `/openapi.json`을 자동 생성하지만, 응답 모델이 없어 응답 스키마는 비어 있음 |
| DB 명세 | `schema.sql`만 있음 | 컬럼 설명이나 제약의 근거 문서는 없음 |
| 결함 목록 | 일부 있음 | B01, B02는 코드 주석과 README에, B03은 `src.jsx` 주석(`BUG: UI state not refreshed`)과 README에 있음 |

결과적으로 지금 시점에서 **"올바른 동작"을 정의하는 기준은 테스트 2개와 코드 주석뿐**입니다. 수정 작업에 앞서 요구사항과 API 계약(상태 코드, 오류 형식, 검증 규칙)을 문서로 확정해야 합니다.

## 9. 기술 부채 및 유지보수 위험 요소

### 9.1 의도된 결함 (실습 대상)

| ID | 위치 | 내용 |
|---|---|---|
| B01 | [main.py:23-25](../backend/main.py#L23-L25) | 빈 제목이나 공백만 있는 제목을 허용함 |
| B02 | [main.py:31](../backend/main.py#L31) | 없는 id를 PATCH하면 404가 아니라 200 `{"ok": true}`를 반환함 |
| B03 | [src.jsx:8](../frontend/src.jsx#L8) | 토글 후 UI 상태를 갱신하지 않음 |

### 9.2 그 밖의 위험 (심각도 순)

| 심각도 | 영역 | 위험 | 근거 |
|---|---|---|---|
| 높음 | 보안 | API에 인증이 없고, RLS를 우회하는 secret key로 모든 행에 접근함. 네트워크에 노출되면 누구나 전체 데이터를 읽고 지울 수 있음 | `main.py:14`, README |
| 높음 | 보안 | `backend/.env`에 실제 키가 있음. Git이 아니어서 `.gitignore`가 적용되지 않으므로, 폴더를 압축해 공유하면 키가 함께 유출됨 | `backend/.env` |
| 중간 | 정합성 | PATCH도 `title` 공백을 검증하지 않음 (B01의 수정 경로 버전). DB에도 `CHECK` 제약이 없음 | `main.py:17-19`, `schema.sql` |
| 중간 | 정합성 | 응답 모델이 없고 PATCH의 응답 모양이 일정하지 않음. 리소스가 없을 때 PATCH와 DELETE의 처리 방식이 다름 | `main.py:26-37` |
| 낮음 | 안정성 | `@lru_cache`로 테이블 요청 빌더 객체 하나를 모든 요청이 공유함. postgrest 2.34.1의 `select/insert/update/delete`는 호출할 때마다 새 `RequestConfig`를 만들기 때문에, 요청 사이에 상태가 섞이지 않는 것을 확인함. 다만 라이브러리 내부 구현에 기대는 구조이므로 클라이언트만 캐시하는 편이 안전함 | `main.py:12-14` |
| 중간 | 안정성 | 프런트엔드에 오류 처리가 전혀 없음. 서버 오류 시 화면이 깨지고 실패가 조용히 묻힘 | `src.jsx:5-9` |
| 중간 | 재현성 | `requirements.txt`와 `package.json`의 버전이 고정되지 않았고 lock 파일이 없음. 설치 시점에 따라 동작이 달라질 수 있음 (예: 현재 pytest에서 anyio 관련 deprecation 경고 발생) | `requirements.txt`, `package.json` |
| 중간 | 테스트 | 테스트 대역이 GET/DELETE를 지원하지 않고 정상 경로 테스트가 없음. 프런트엔드 테스트는 0개 | `test_main.py` |
| 낮음 | 설정 | API 주소와 CORS origin이 하드코딩됨. 포트나 배포 환경이 바뀌면 코드를 고쳐야 함 | `src.jsx`, `main.py:11` |
| 낮음 | 구조 | 백엔드와 프런트엔드가 각각 파일 하나로 되어 있고, 한 줄에 여러 문장을 쓰는 압축된 스타일임. 기능이 늘어나면 읽기와 리뷰가 급격히 어려워짐 | 전체 |
| 낮음 | 빌드 | Vite React 플러그인이 없어 `import React`에 의존하고 Fast Refresh가 안 됨. `vite`가 `dependencies`에 있음 | `package.json` |
| 낮음 | DB | 마이그레이션 도구가 없음. `updated_at`, 소유자(`user_id`), 정렬 인덱스가 없음 | `schema.sql` |
| 낮음 | 이력 | Git 저장소가 아니어서 변경 추적이나 리뷰를 할 수 없음 | – |
| 낮음 | 기능 | 제목 수정 API는 있지만 UI가 없음 | `main.py:17`, `src.jsx` |

### 9.3 다음 단계 제안 (참고)

1. `git init` 후 현재 상태를 기준 커밋으로 남깁니다 (`.env`는 제외되는지 확인).
2. 요구사항과 API 계약 문서를 작성합니다: 검증 규칙, 상태 코드, 오류 응답 형식, 응답 스키마.
3. 테스트 대역에 `select/order/delete`를 추가하고, 상태를 가진 Fake로 바꿔 정상 경로까지 덮도록 보강합니다.
4. B01 → B02 → B03 순서로 테스트를 먼저 작성한 뒤 수정합니다 (B03은 프런트엔드 테스트 도구 도입이 필요).
5. 의존성 버전을 고정하고, API 주소와 CORS 설정을 환경변수로 옮깁니다.

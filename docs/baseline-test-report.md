# legacy-v1 기준선(Baseline) 테스트 보고서

- 실행일: 2026-12-02
- 목적: 버그를 고치기 전의 실행 환경, 테스트 상태, 연동 상태를 기록해 이후 수정 결과와 비교할 기준점으로 삼기
- 원칙
  - 소스와 버그를 수정하지 않았습니다.
  - 프로젝트 폴더에 파일을 만들지 않았습니다. 이 문서는 예외입니다.
  - 운영 DB에는 쓰기를 하지 않았습니다.
- 관련 문서: [codebase-analysis.md](codebase-analysis.md), [bug-report.md](bug-report.md)

### 테스트 환경을 격리한 방식

| 대상 | 방식 |
|---|---|
| Backend 단위 테스트 | `FakeTable` 테스트 대역을 사용하므로 실제 DB를 호출하지 않습니다. `-p no:cacheprovider` 옵션으로 `.pytest_cache`도 바꾸지 않았습니다 |
| Backend 서버 기동 | `SUPABASE_URL=http://127.0.0.1:9`라는 연결되지 않는 더미 주소로 임시 포트 8765에서 실행했습니다. 확인 후 프로세스를 종료했습니다 |
| Frontend | 원본 3개 파일을 스크래치 폴더에 복사해 `npm install`, `vite build`, `vite`를 실행했습니다. 프로젝트에는 `node_modules`나 `package-lock.json`이 생기지 않았습니다 |
| Supabase | 사용자가 승인한 **읽기 전용** 쿼리만 시도했습니다 (`limit 0`, `count`). INSERT, UPDATE, DELETE는 실행하지 않았습니다 |

---

## 1. 실행 환경

| 항목 | 요구 | 확인 결과 | 상태 |
|---|---|---|---|
| Python | 3.10 이상 (`str \| None` 문법) | 3.12.7 | PASS |
| Backend 패키지 | `requirements.txt` (버전 미고정) | fastapi 0.139.2, starlette 1.3.1, pydantic 2.12.5, uvicorn 0.51.0, pytest 9.2.0, httpx 0.28.1, supabase 2.34.1, postgrest 2.34.1, python-dotenv 1.2.2 | PASS (가상환경이 아니라 전역 및 사용자 site-packages에 설치됨) |
| Node / npm | Vite 6 기준 Node 18 이상 | Node 24.18.0 / npm 11.16.0 | PASS |
| Frontend 패키지 | `package.json` (`^` 범위) | 프로젝트 폴더에는 미설치(`node_modules` 없음). 복사본에서 설치한 결과: react 19.3.1, react-dom 19.3.1, vite 6.4.6 | PASS (복사본 기준) |
| `backend/.env` | `SUPABASE_URL`, `SUPABASE_SECRET_KEY` | 두 값 모두 설정됨. URL은 `https://<20자 ref>.supabase.co` 형식, 키는 `sb_` 접두어를 가진 secret key 형식 (값은 기록하지 않음) | 형식 PASS |
| Supabase CLI | 선택 사항 | 미설치. 로컬 Supabase나 마이그레이션 도구를 사용할 수 없음 | N/A |
| Lock 파일 | – | `package-lock.json` 없음, Python lock 없음 | 재현성 위험 |

---

## 2. 기존 테스트 실행 결과

명령: `cd backend && python -m pytest -p no:cacheprovider -v`

결과: **2 failed, 1 warning in 2.40s**

이전에 남아 있던 `.pytest_cache/v/cache/lastfailed`의 기록(두 테스트 모두 실패)과도 같은 결과입니다.

| 테스트 이름 | 테스트 목적 | 기대 결과 | 실제 결과 | 판정 | 실패 / 미실행 원인 |
|---|---|---|---|---|---|
| `test_main.py::test_blank_title` | 공백만 있는 제목으로 할 일을 생성하지 못하는지 확인 (B01 회귀) | `POST /api/todos` `{"title":"   "}`에 대해 `422` | `201 Created` | **FAIL** | `Create.title`에 공백이나 최소 길이 검증이 없음 ([main.py:15-16](../backend/main.py#L15-L16)). README에 적힌 **의도된 결함 B01** |
| `test_main.py::test_missing_update` | 없는 id를 수정하면 404가 나오는지 확인 (B02 회귀) | `PATCH /api/todos/00000000-...-0001` `{"completed":true}`에 대해 `404` | `200 OK` `{"ok": true}` | **FAIL** | 수정된 행이 0개일 때 성공을 반환함 ([main.py:31](../backend/main.py#L31)). README에 적힌 **의도된 결함 B02** |

**경고**: `PytestRemovedIn10Warning: _pytest.python.CallSpec2 has been renamed`

이 경고는 설치된 anyio pytest 플러그인과 pytest 9.2 사이의 호환성 문제입니다. 지금은 테스트 결과에 영향이 없습니다. 다만 pytest 10에서는 anyio 플러그인이 로드되지 않아 테스트가 깨질 수 있습니다. 버전이 고정되지 않은 데서 오는 위험입니다.

### 존재하지 않는 테스트 (미실행)

| 영역 | 상태 | 원인 |
|---|---|---|
| Backend GET / DELETE / 정상 경로 | **SKIP** (테스트 없음) | 해당 테스트가 없음. `FakeTable`에 `select`, `order`, `delete`가 구현되지 않아 지금 대역으로는 작성할 수도 없음 |
| Frontend 단위 / 컴포넌트 테스트 | **SKIP** (테스트 없음) | 테스트 프레임워크가 없고 `package.json`에 `test` 스크립트가 없음 |
| Supabase 통합 테스트 | **SKIP** (테스트 없음) | 통합 테스트 코드가 없음. 아래 §3.3에서 보듯 DB에 연결할 수도 없음 |
| E2E (브라우저) | **SKIP** (테스트 없음) | 도구가 없음. README는 B03을 "브라우저에서 수동 재현"하라고 안내함 |

---

## 3. 연동 상태

### 3.1 Backend

| # | 확인 항목 | 기대 결과 | 실제 결과 | 판정 | 비고 |
|---|---|---|---|---|---|
| BE-1 | 모듈 import와 앱 생성 | 오류 없음 | 정상 (pytest 수집 성공) | PASS | |
| BE-2 | `uvicorn main:app` 기동 | 서버 기동 | 포트 8765에서 기동 | PASS | DB 연결은 첫 요청 때 일어나므로, 잘못된 설정으로도 기동은 성공함 |
| BE-3 | `GET /openapi.json`, `GET /docs` | 200, 라우트 4개 | 200, `/api/todos` [get, post], `/api/todos/{key}` [patch, delete] | PASS | 응답 스키마가 모두 `{}` (`response_model` 없음, bug-report B09) |
| BE-4 | CORS preflight, `Origin: http://localhost:5173` | 200과 `allow-origin` 헤더 | 200, `access-control-allow-origin: http://localhost:5173` | PASS | |
| BE-5 | CORS preflight, `Origin: http://localhost:5174` | (설정상 거부 예상) | 400 Bad Request | 예상대로 | Vite가 다른 포트로 뜨면 모든 요청이 실패함 (bug-report B12) |
| BE-6 | DB에 연결할 수 없을 때 `GET /api/todos` | JSON 오류 본문과 CORS 헤더 | 평문 `Internal Server Error` [500] | FAIL (기존 결함) | bug-report B06 |

### 3.2 Frontend

| # | 확인 항목 | 기대 결과 | 실제 결과 | 판정 | 비고 |
|---|---|---|---|---|---|
| FE-1 | `npm install` | 성공 | 17개 패키지 설치, 9초 | PASS | `esbuild` postinstall 스크립트가 npm `allowScripts` 정책 때문에 승인 대기 상태라는 경고가 나옴. 빌드에는 영향 없음 |
| FE-2 | `vite build` | 성공 | 모듈 22개 변환, `index.js` 224.33 kB (gzip 69.79 kB), 1.53초 | PASS | |
| FE-3 | `vite` 개발 서버 | 기동, `/`와 `/src.jsx`가 200 | 750ms 만에 준비됨, 둘 다 200 | PASS | JSX가 `React.createElement`로 변환됨. React 플러그인이 없어 Fast Refresh가 안 됨 |
| FE-4 | 화면 동작 (브라우저) | – | 미실행 | **SKIP** | 브라우저 자동화를 사용하지 않음. 실제 DB도 연결되지 않아 의미 있는 화면 동작 확인이 불가능함 |

### 3.3 Supabase

| # | 확인 항목 | 기대 결과 | 실제 결과 | 판정 | 원인 |
|---|---|---|---|---|---|
| DB-1 | 외부 네트워크 / DNS | 정상 | `example.com`, `supabase.com`, `api.supabase.com` 모두 이름 확인됨 | PASS | 네트워크와 샌드박스에는 문제가 없음 |
| DB-2 | `.env`의 프로젝트 호스트 DNS 조회 | 이름 확인됨 | `getaddrinfo failed (Errno 11001)`, 호스트에 해당하는 DNS 레코드가 없음 | **FAIL** | 해당 Supabase 프로젝트가 **삭제되었거나 project ref가 잘못된 것으로 추정됨**. 일시 중지(paused)된 프로젝트는 보통 DNS가 유지되므로 가능성이 낮음 |
| DB-3 | `todos` 테이블 존재와 컬럼(`id,title,completed,created_at`) 조회 (읽기 전용, `limit 0`) | 행 개수 반환 | `ConnectError` | **SKIP (차단됨)** | DB-2 때문에 연결할 수 없음 |
| DB-4 | `order('created_at')` 조회 (읽기 전용) | 성공 | `ConnectError` | **SKIP (차단됨)** | DB-2 때문 |
| DB-5 | 쓰기 경로 (생성, 수정, 삭제) | – | 미실행 | **SKIP** | 사용자가 읽기 전용만 승인함. 테스트 전용 프로젝트인지 확인되지 않음 |
| DB-6 | RLS 정책 (anon 키로 접근이 거부되는지) | – | 미실행 | **SKIP** | anon/publishable 키가 없음. DB에도 연결할 수 없음 |
| DB-7 | `schema.sql`과 실제 스키마 일치 여부 | – | 미실행 | **SKIP** | DB-2 때문 |

**결론**: 지금 설정으로는 **Backend와 Supabase가 연동되지 않습니다**. 실제 DB를 쓰는 CRUD 동작(영속성, 정렬, RLS)은 이번 기준선에서 검증하지 못했습니다. 따라서 기준선 테스트 결과는 테스트 대역(FakeTable) 기반의 단위 테스트 결과뿐입니다.

---

## 4. 종합

| 구분 | PASS | FAIL | SKIP |
|---|---|---|---|
| 기존 자동 테스트 (pytest) | 0 | 2 (의도된 결함 B01, B02) | – |
| Backend 연동 확인 | 4 (+1 예상대로 거부) | 1 (B06) | – |
| Frontend 확인 | 3 | 0 | 1 |
| Supabase 확인 | 1 | 1 (DNS) | 5 |

### 다음 단계를 위해 필요한 조치

1. **테스트 전용 Supabase 프로젝트 확보** (차단 요소)
   - 실습 전용 프로젝트를 새로 만들거나 기존 프로젝트를 확인합니다.
   - `backend/.env`의 `SUPABASE_URL`과 `SUPABASE_SECRET_KEY`를 갱신합니다.
   - `schema.sql`을 적용합니다 (README 절차: 기존 테이블은 삭제하지 않음).
   - 또는 Supabase CLI로 로컬 스택(`supabase start`)을 띄우면 운영 DB와 완전히 분리할 수 있습니다.
2. DB가 확보되면 DB-3~DB-7을 다시 실행해 기준선을 보완합니다. 쓰기 테스트는 테스트 표식이 붙은 행만 쓰고 바로 정리하는 방식으로 진행합니다.
3. 재현 가능한 환경을 만듭니다: Python 가상환경, 버전 고정, `package-lock.json`.
4. 테스트 공백을 메웁니다: `FakeTable`을 확장하고 Frontend 테스트 도구를 도입합니다 ([bug-report.md §4](bug-report.md)).

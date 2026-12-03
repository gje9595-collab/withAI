"""버그 재현 테스트 (docs/bug-report.md, docs/fix-plan.md §4·§5 기준).

수준 표기
- [Unit]            모델·함수를 직접 호출. HTTP·DB 없음
- [Integration]     TestClient + FakeTable(conftest.py). 라우팅·검증·미들웨어까지 포함
- [Integration-DB]  실제 Supabase. RUN_REAL_DB_TESTS=1일 때만 실행

기존 테스트 재사용 (test_main.py, 중복 작성하지 않음)
- B01 → test_main.py::test_blank_title    [Integration]
- B02 → test_main.py::test_missing_update [Integration]
- R2/R3 → test_main.py::test_get_todos, test_create_todo

Frontend 버그(B03, B07, B11)는 frontend/e2e/*.spec.js (Playwright)에 있다.
기대값은 fix-plan의 결정 기본값(D1~D6)을 따른다.
"""
import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from postgrest.exceptions import APIError
from pydantic import ValidationError

import main
from main import Create, Patch, app

ORIGIN = "http://localhost:5173"
MISSING_ID = "00000000-0000-4000-8000-000000000001"
TODO_FIELDS = {"id", "title", "completed", "created_at"}


@pytest.fixture
def client():
    # 처리되지 않은 예외도 브라우저가 실제로 받는 응답(평문 500 등)으로 확인한다.
    return TestClient(app, raise_server_exceptions=False)


# ---------------------------------------------------------------- B04
# [Unit][B04] PATCH 모델이 빈 제목·공백 제목을 받아들인다
@pytest.mark.parametrize("title", ["", "   ", "\t\n"])
def test_b04_patch_rejects_blank_title(title):
    with pytest.raises(ValidationError):
        Patch(title=title)


# ---------------------------------------------------------------- B05
# [Unit][B05] 제목 앞뒤 공백이 정리되지 않는다 (POST·PATCH 공통)
@pytest.mark.parametrize("model", [Create, Patch])
def test_b05_title_is_trimmed(model):
    assert model(title="  a  ").title == "a"


# [Unit][B05] 200자(D1)를 넘는 제목을 받아들인다 (POST·PATCH 공통)
@pytest.mark.parametrize("model", [Create, Patch])
def test_b05_title_over_200_chars_rejected(model):
    with pytest.raises(ValidationError):
        model(title="x" * 201)


# [Unit][B05] 경계값(회귀): 200자 제목은 허용되어야 한다
def test_b05_title_200_chars_allowed():
    assert Create(title="x" * 200).title == "x" * 200


# [Integration-DB][B05] DB에 제목 제약이 없어 SQL/클라이언트로 공백 제목이 직접 들어간다
@pytest.mark.realdb
def test_b05_db_rejects_blank_title():
    table = main.repo()
    inserted = []
    try:
        with pytest.raises(APIError):
            inserted = table.insert({"title": "   "}).execute().data
    finally:
        for row in inserted:  # 제약이 없어 들어간 테스트 행은 지운다
            table.delete().eq("id", row["id"]).execute()


# ---------------------------------------------------------------- B06
# [Integration][B06] DB 연결 실패가 평문 500 + CORS 헤더 없음으로 나간다 (기대: 503 JSON, D4)
@pytest.mark.parametrize(
    "method, path, body",
    [
        ("GET", "/api/todos", None),
        ("POST", "/api/todos", {"title": "a"}),
        ("PATCH", f"/api/todos/{MISSING_ID}", {"completed": True}),
        ("DELETE", f"/api/todos/{MISSING_ID}", None),
    ],
)
def test_b06_db_unavailable_returns_json_503_with_cors(client, fake_db, method, path, body):
    fake_db.raise_on_execute = httpx.ConnectError("getaddrinfo failed")

    res = client.request(method, path, json=body, headers={"Origin": ORIGIN})

    assert res.status_code == 503
    assert res.headers.get("access-control-allow-origin") == ORIGIN
    assert res.json() == {"detail": "Database unavailable"}


# [Integration][B06] DB 오류·예상 밖 예외가 평문 500 + CORS 헤더 없음 (기대: JSON 500, 내부 메시지 비노출)
@pytest.mark.parametrize(
    "error",
    [
        APIError({"message": "internal-secret-detail", "code": "23514"}),
        RuntimeError("internal-secret-detail"),
    ],
    ids=["APIError", "RuntimeError"],
)
def test_b06_db_error_returns_json_500_with_cors(client, fake_db, error):
    fake_db.raise_on_execute = error

    res = client.get("/api/todos", headers={"Origin": ORIGIN})

    assert res.status_code == 500
    assert res.headers.get("access-control-allow-origin") == ORIGIN
    assert res.headers.get("content-type", "").startswith("application/json")
    assert "internal-secret-detail" not in res.text


# ---------------------------------------------------------------- B08
# [Unit][B08] {"title": null}이 필드 생략과 구분되지 않아 "Empty patch"로 안내된다
@pytest.mark.parametrize("body", [{"title": None}, {"completed": None}])
def test_b08_patch_rejects_explicit_null(body):
    with pytest.raises(ValidationError):
        Patch.model_validate(body)


# ---------------------------------------------------------------- B09
# [Integration][B09] OpenAPI 응답 스키마가 모두 비어 있다
@pytest.mark.parametrize(
    "path, method, status",
    [
        ("/api/todos", "get", "200"),
        ("/api/todos", "post", "201"),
        ("/api/todos/{key}", "patch", "200"),
        ("/api/todos/{key}", "delete", "200"),
    ],
)
def test_b09_openapi_declares_response_schema(client, path, method, status):
    spec = client.get("/openapi.json").json()
    schema = spec["paths"][path][method]["responses"][status]["content"]["application/json"]["schema"]
    assert schema != {}


# [Integration][B09] response_model이 없어 DB의 여분 컬럼이 그대로 응답에 노출된다
def test_b09_response_contains_only_todo_fields(client, fake_db):
    fake_db.extra_columns = {"internal_note": "should-not-leak"}
    fake_db.add("a")

    res = client.get("/api/todos")

    assert res.status_code == 200
    assert set(res.json()[0]) == TODO_FIELDS


# ---------------------------------------------------------------- B10
# [Unit][B10] completed에 boolean이 아닌 값이 들어오면 true로 변환된다 (D6)
@pytest.mark.parametrize("value", ["yes", 1])
def test_b10_completed_must_be_strict_bool(value):
    with pytest.raises(ValidationError):
        Patch(completed=value)


# [Unit][B10] 알 수 없는 필드를 조용히 무시한다 (D5)
@pytest.mark.parametrize(
    "model, body",
    [
        (Create, {"title": "a", "completed": True, "id": "hack"}),
        (Patch, {"foo": 1}),
    ],
    ids=["Create", "Patch"],
)
def test_b10_unknown_fields_rejected(model, body):
    with pytest.raises(ValidationError):
        model.model_validate(body)


# ---------------------------------------------------------------- B12
# [Integration][B12] CORS origin이 하드코딩되어 127.0.0.1:5173 접속이 preflight에서 거부된다
def test_b12_preflight_allows_127_0_0_1(client):
    res = client.options(
        "/api/todos",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert res.status_code == 200
    assert res.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"


# ---------------------------------------------------------------- B13
# [Unit][B13] insert 결과가 비면 data[0]에서 IndexError가 난다 (기대: 명시적 HTTPException 500)
def test_b13_empty_insert_result_raises_http_exception(fake_db):
    fake_db.empty_insert = True
    with pytest.raises(HTTPException) as exc:
        main.create(Create(title="a"), db=fake_db)
    assert exc.value.status_code == 500


# ---------------------------------------------------------------- B14
# [Integration][B14] 환경변수가 없어도 서버가 기동된다 (기대: 기동 시점에 실패)
def test_b14_startup_fails_without_supabase_env(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    main.repo.cache_clear()
    try:
        with pytest.raises(Exception, match="SUPABASE_URL"):
            with TestClient(app):  # lifespan(startup) 실행
                pass
    finally:
        main.repo.cache_clear()


# ---------------------------------------------------------------- B15
# [Unit][B15] 보조 정렬 키(id)가 없어 created_at 동률 행의 순서가 보장되지 않는다
def test_b15_list_has_secondary_order_by_id(fake_db):
    main.get(db=fake_db)
    assert fake_db.order_calls == ["created_at", "id"]


# ================================================================ 회귀 (대역이 정상 경로를 올바르게 흉내 내는지 확인)
# 이 테스트들이 PASS여야 위의 FAIL을 "환경"이 아니라 "결함" 때문이라고 볼 수 있다.

# [Integration][R4] 존재하는 항목 PATCH → 200, 수정된 Todo
@pytest.mark.parametrize("body", [{"completed": True}, {"title": "새 제목"}])
def test_r4_patch_existing(client, fake_db, body):
    row = fake_db.add("원래 제목")
    res = client.patch(f"/api/todos/{row['id']}", json=body)
    assert res.status_code == 200
    assert res.json() == {**row, **body}


# [Integration][R5] 존재하는 항목 DELETE → 200 {"ok": true}
def test_r5_delete_existing(client, fake_db):
    row = fake_db.add("a")
    res = client.delete(f"/api/todos/{row['id']}")
    assert (res.status_code, res.json()) == (200, {"ok": True})
    assert fake_db.rows == []


# [Integration][R6] 없는 id DELETE → 404 {"detail": "Not Found"}
def test_r6_delete_missing(client):
    res = client.delete(f"/api/todos/{MISSING_ID}")
    assert (res.status_code, res.json()) == (404, {"detail": "Not Found"})


# [Integration][R7] 빈 PATCH → 422 {"detail": "Empty patch"}
def test_r7_empty_patch(client, fake_db):
    row = fake_db.add("a")
    res = client.patch(f"/api/todos/{row['id']}", json={})
    assert (res.status_code, res.json()) == (422, {"detail": "Empty patch"})


# [Integration][R8] 경로 id가 UUID가 아니면 422
def test_r8_non_uuid_path(client):
    assert client.patch("/api/todos/abc", json={"completed": True}).status_code == 422


# [Integration][R10] localhost:5173 preflight 허용
def test_r10_preflight_localhost_5173(client):
    res = client.options(
        "/api/todos",
        headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST"},
    )
    assert res.status_code == 200
    assert res.headers.get("access-control-allow-origin") == ORIGIN

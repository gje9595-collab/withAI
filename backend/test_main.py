from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


# [Integration][B01] 공백 제목 등록 검증 (기대 422)
def test_blank_title():
    response = client.post(
        "/api/todos",
        json={"title": "   "}
    )

    assert response.status_code == 422


# [Integration][B02] 존재하지 않는 항목 수정 검증 (기대 404)
def test_missing_update():
    missing_id = "00000000-0000-0000-0000-000000000000"

    response = client.patch(
        f"/api/todos/{missing_id}",
        json={"title": "수정 테스트"}
    )

    assert response.status_code == 404


# [Integration][R3] 정상 등록 기능 회귀 테스트
def test_create_todo():
    response = client.post(
        "/api/todos",
        json={"title": "회의 준비"}
    )

    assert response.status_code == 201
    assert response.json()["title"] == "회의 준비"


# [Integration][R2] 정상 조회 기능 회귀 테스트
def test_get_todos():
    response = client.get("/api/todos")

    assert response.status_code == 200
    assert isinstance(response.json(), list)
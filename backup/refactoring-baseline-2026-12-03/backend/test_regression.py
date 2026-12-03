"""회귀 테스트 REG-001~007 (DAY2 STEP 4 정의, docs/fix-plan.md §5 R1~R17과 대응).

| ID      | 항목                     | 이 파일                                   | 재사용하는 기존 테스트                                   |
|---------|--------------------------|-------------------------------------------|----------------------------------------------------------|
| REG-001 | 정상 등록                | test_reg001_*                             | test_main.py::test_create_todo (R3)                      |
| REG-002 | 목록 조회                | test_reg002_*                             | test_main.py::test_get_todos (R2)                        |
| REG-003 | 제목 수정 (API만, UI 없음) | test_reg003_*                           | test_bug_repro.py::test_r4_patch_existing[body1]         |
| REG-004 | 완료 상태 변경           | test_reg004_*                             | test_bug_repro.py::test_r4_patch_existing[body0]         |
| REG-005 | 삭제 (해당 항목만)       | test_reg005_*                             | test_bug_repro.py::test_r5_delete_existing, test_r6_*    |
| REG-006 | 서버 재시작 후 데이터 유지 | test_reg006_* (realdb)                  | 없음                                                     |
| REG-007 | 새로고침 후 DB·UI 일치   | frontend/e2e/regression.todo.spec.js      | frontend/e2e/todo.spec.js                                |

수준
- [Integration]     TestClient + FakeTable(conftest.py). 기본 실행.
- [Integration-DB]  설정된 테스트 DB(SUPABASE_URL)를 사용한다. RUN_REAL_DB_TESTS=1일 때만 실행된다.
                    운영 DB를 가리키는 설정으로 실행하지 않는다. 테스트가 만든 행(TAG 접두어)만 지운다.
"""
import os
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

import main
from main import app

TODO_FIELDS = {"id", "title", "completed", "created_at"}
BACKEND_DIR = Path(__file__).resolve().parent


@pytest.fixture
def client():
    return TestClient(app, raise_server_exceptions=False)


# ====================================================================== [Integration] 메모리 대역

# [Integration][REG-001] 정상 등록: 201, Todo 4개 필드, completed=false, 저장됨 (한글 제목 포함)
def test_reg001_create_returns_todo_and_persists(client, fake_db):
    res = client.post("/api/todos", json={"title": "장보기"})

    assert res.status_code == 201
    body = res.json()
    assert set(body) == TODO_FIELDS
    assert (body["title"], body["completed"]) == ("장보기", False)
    uuid.UUID(body["id"])
    assert fake_db.rows == [body]


# [Integration][REG-002] 목록 조회: 저장된 데이터 전부, created_at 오름차순, 각 원소 4개 필드
def test_reg002_list_returns_saved_rows_in_created_order(client, fake_db):
    rows = [fake_db.add(t) for t in ("첫째", "둘째", "셋째")]
    fake_db.rows.reverse()  # 저장 순서와 무관하게 created_at 기준으로 정렬되는지 확인

    res = client.get("/api/todos")

    assert res.status_code == 200
    assert res.json() == rows
    assert all(set(item) == TODO_FIELDS for item in res.json())


# [Integration][REG-003] 제목 수정: 대상 행의 제목만 바뀌고 completed·다른 행은 그대로
def test_reg003_patch_title_updates_only_target(client, fake_db):
    target = fake_db.add("수정 전", completed=True)
    other = fake_db.add("다른 항목")

    res = client.patch(f"/api/todos/{target['id']}", json={"title": "수정 후"})

    assert res.status_code == 200
    assert res.json() == {**target, "title": "수정 후"}
    assert fake_db.rows == [{**target, "title": "수정 후"}, other]


# [Integration][REG-004] 완료 상태 변경: title 없는 PATCH가 허용되고 true↔false 모두 반영
def test_reg004_toggle_completed_both_ways(client, fake_db):
    row = fake_db.add("완료 처리")

    on = client.patch(f"/api/todos/{row['id']}", json={"completed": True})
    off = client.patch(f"/api/todos/{row['id']}", json={"completed": False})

    assert (on.status_code, on.json()) == (200, {**row, "completed": True})
    assert (off.status_code, off.json()) == (200, {**row, "completed": False})
    assert fake_db.rows == [row]


# [Integration][REG-005] 삭제: 지정한 항목만 지워지고 나머지는 남는다
def test_reg005_delete_removes_only_target(client, fake_db):
    a, b, c = (fake_db.add(t) for t in ("A", "B", "C"))

    res = client.delete(f"/api/todos/{b['id']}")

    assert (res.status_code, res.json()) == (200, {"ok": True})
    assert client.get("/api/todos").json() == [a, c]


# ====================================================================== [Integration-DB] 테스트 DB

TAG = f"[REG-{uuid.uuid4().hex[:8]}]"


@pytest.fixture
def db_client():
    """실제 repo()(SUPABASE_URL)를 쓰는 클라이언트. 끝나면 TAG로 시작하는 행만 지운다."""
    main.repo.cache_clear()
    c = TestClient(app)
    yield c
    for row in c.get("/api/todos").json():
        if row["title"].startswith(TAG):
            c.delete(f"/api/todos/{row['id']}")
    main.repo.cache_clear()


# [Integration-DB][REG-001~005] 등록 → 조회 → 제목 수정 → 완료 변경 → 삭제 (해당 항목만)
@pytest.mark.realdb
def test_reg001_005_crud_against_test_db(db_client):
    c = db_client
    a = c.post("/api/todos", json={"title": f"{TAG} A"})
    b = c.post("/api/todos", json={"title": f"{TAG} B"})
    assert (a.status_code, b.status_code) == (201, 201)
    a, b = a.json(), b.json()
    assert set(a) == TODO_FIELDS and a["completed"] is False

    mine = [r for r in c.get("/api/todos").json() if r["title"].startswith(TAG)]
    assert mine == [a, b]  # created_at 오름차순, DB가 준 값 그대로

    renamed = c.patch(f"/api/todos/{a['id']}", json={"title": f"{TAG} A2"})
    assert (renamed.status_code, renamed.json()) == (200, {**a, "title": f"{TAG} A2"})

    done = c.patch(f"/api/todos/{a['id']}", json={"completed": True})
    assert (done.status_code, done.json()) == (200, {**a, "title": f"{TAG} A2", "completed": True})

    assert c.delete(f"/api/todos/{b['id']}").json() == {"ok": True}
    mine = [r for r in c.get("/api/todos").json() if r["title"].startswith(TAG)]
    assert mine == [{**a, "title": f"{TAG} A2", "completed": True}]


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start_backend(port):
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--port", str(port)],
        cwd=BACKEND_DIR,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.time() + 30
    while time.time() < deadline:
        try:
            if httpx.get(f"http://127.0.0.1:{port}/docs", timeout=1).status_code == 200:
                return proc
        except httpx.HTTPError:
            pass
        if proc.poll() is not None:
            break
        time.sleep(0.2)
    proc.kill()
    raise RuntimeError("Backend가 기동되지 않았습니다")


def _stop_backend(proc):
    proc.terminate()
    proc.wait(timeout=15)


# [Integration-DB][REG-006] Backend 프로세스를 재시작해도 등록·수정한 데이터가 유지된다
@pytest.mark.realdb
def test_reg006_data_survives_backend_restart():
    port = _free_port()
    base = f"http://127.0.0.1:{port}/api/todos"
    created = None
    proc = _start_backend(port)
    try:
        created = httpx.post(base, json={"title": f"{TAG} 재시작"}).json()
        updated = httpx.patch(f"{base}/{created['id']}", json={"completed": True}).json()
        _stop_backend(proc)

        proc = _start_backend(port)  # 새 프로세스: 메모리에 남은 상태 없음
        after = [r for r in httpx.get(base).json() if r["id"] == created["id"]]
        assert after == [updated]
        assert updated["completed"] is True
    finally:
        if proc.poll() is None:
            if created:
                httpx.delete(f"{base}/{created['id']}")
            _stop_backend(proc)

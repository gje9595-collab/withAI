"""테스트 공통 설정.

- 모든 테스트에 메모리 대역(FakeTable)을 `repo` 의존성으로 주입한다.
  README 원칙: 테스트 대역은 실제 DB를 호출하지 않는다.
- `@pytest.mark.realdb` 테스트만 실제 Supabase를 쓴다.
  `RUN_REAL_DB_TESTS=1`일 때만 실행되고, 아니면 SKIP된다.
"""
import itertools
import os
import uuid
from types import SimpleNamespace

import pytest

from main import app, repo


class FakeQuery:
    """supabase-py 쿼리 빌더 중 main.py가 쓰는 부분만 흉내 낸다."""

    def __init__(self, table, op, payload=None):
        self.table, self.op, self.payload = table, op, payload
        self.filters, self.orders = [], []

    def order(self, column, *args, **kwargs):
        self.orders.append(column)
        self.table.order_calls.append(column)
        return self

    def eq(self, column, value):
        self.filters.append((column, str(value)))
        return self

    def _matches(self, row):
        return all(str(row.get(c)) == v for c, v in self.filters)

    def execute(self):
        t = self.table
        if t.raise_on_execute is not None:
            raise t.raise_on_execute

        if self.op == "select":
            rows = [dict(r) for r in t.rows]
            # PostgREST처럼 지정한 정렬 키만 적용한다 (뒤 키부터 안정 정렬).
            for column in reversed(self.orders):
                rows.sort(key=lambda r: r[column])
            return SimpleNamespace(data=rows)

        if self.op == "insert":
            if t.empty_insert:
                return SimpleNamespace(data=[])
            row = t.make_row(**self.payload)
            t.rows.append(row)
            return SimpleNamespace(data=[dict(row)])

        hit = [r for r in t.rows if self._matches(r)]
        if self.op == "update":
            for r in hit:
                r.update(self.payload)
        elif self.op == "delete":
            for r in hit:
                t.rows.remove(r)
        # PostgREST는 0행이 영향을 받으면 data=[]를 돌려준다.
        return SimpleNamespace(data=[dict(r) for r in hit])


class FakeTable:
    def __init__(self):
        self.rows = []
        self.order_calls = []
        self.raise_on_execute = None   # 예: httpx.ConnectError(...)
        self.empty_insert = False      # insert 결과가 빈 배열
        self.extra_columns = {}        # 응답에 섞일 여분 컬럼
        self._seq = itertools.count(1)

    def make_row(self, title, completed=False, **_ignored):
        n = next(self._seq)
        return {
            "id": str(uuid.uuid4()),
            "title": title,
            "completed": completed,
            "created_at": f"2026-12-02T00:00:{n:02d}.000000+00:00",
            **self.extra_columns,
        }

    def add(self, title, completed=False):
        row = self.make_row(title, completed)
        self.rows.append(row)
        return dict(row)

    def select(self, *_columns):
        return FakeQuery(self, "select")

    def insert(self, payload):
        return FakeQuery(self, "insert", payload)

    def update(self, payload):
        return FakeQuery(self, "update", payload)

    def delete(self):
        return FakeQuery(self, "delete")


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "realdb: 실제 Supabase에 연결하는 통합 테스트 (RUN_REAL_DB_TESTS=1일 때만 실행)"
    )


@pytest.fixture(autouse=True)
def fake_db(request):
    if request.node.get_closest_marker("realdb"):
        if os.environ.get("RUN_REAL_DB_TESTS") != "1":
            pytest.skip("실제 DB 테스트: RUN_REAL_DB_TESTS=1과 테스트용 Supabase 설정이 필요합니다")
        yield None
        return

    fake = FakeTable()
    app.dependency_overrides[repo] = lambda: fake
    yield fake
    app.dependency_overrides.pop(repo, None)

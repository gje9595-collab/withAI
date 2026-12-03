"""데이터 접근: supabase 테이블 쿼리 빌더를 감싼다.

HTTP 의미(404, 422 등)는 라우터가 정한다. 여기서는 행(dict) 또는 None(0행)만 돌려준다.
table은 supabase-py의 `client.table("todos")` 또는 테스트 대역(conftest.FakeTable)이다.
"""


def _first(rows):
    return rows[0] if rows else None


class TodoRepository:
    def __init__(self, table):
        self.table = table

    def list(self):
        # B15: created_at 동률일 때 순서를 고정하는 보조 정렬
        return self.table.select('*').order('created_at').order('id').execute().data

    def create(self, title):
        return _first(self.table.insert(dict(title=title, completed=False)).execute().data)

    def update(self, key, values):
        return _first(self.table.update(values).eq('id', str(key)).execute().data)

    def delete(self, key):
        return _first(self.table.delete().eq('id', str(key)).execute().data)

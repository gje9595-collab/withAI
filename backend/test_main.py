from types import SimpleNamespace
from fastapi.testclient import TestClient
from main import app, repo
class FakeTable:
    def insert(self, data): self.rows=[data]; return self
    def update(self, data): self.rows=[]; return self
    def eq(self, *args): return self
    def execute(self): return SimpleNamespace(data=self.rows)
app.dependency_overrides[repo] = FakeTable
client=TestClient(app)
def test_blank_title():
    assert client.post('/api/todos',json={'title':'   '}).status_code == 422
def test_missing_update():
    assert client.patch('/api/todos/00000000-0000-4000-8000-000000000001',json={'completed':True}).status_code == 404

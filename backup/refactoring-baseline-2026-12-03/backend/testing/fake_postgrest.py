"""테스트 전용 로컬 DB 대역: Supabase REST(PostgREST)의 `todos` 테이블을 흉내 내는 HTTP 서버.

왜 필요한가
- 실습용 Supabase 프로젝트에 연결할 수 없을 때(docs/baseline-test-report.md DB-2),
  실제 Backend 프로세스 + 실제 supabase-py 클라이언트 + 실제 브라우저로 회귀 테스트를 돌리기 위한 것이다.
- 데이터를 JSON 파일에 저장하므로 Backend를 재시작해도 데이터가 남는다(REG-006 확인용).
- 운영 DB와 완전히 분리된다. 이 서버는 127.0.0.1에서만 연결을 받는다.

흉내 내는 범위 (backend/main.py가 쓰는 것만)
- GET    /rest/v1/todos?select=*&order=created_at.asc,id.asc
- POST   /rest/v1/todos              (Prefer: return=representation → 201, 생성된 행 배열)
- PATCH  /rest/v1/todos?id=eq.<uuid> (200, 수정된 행 배열. 0행이면 [])
- DELETE /rest/v1/todos?id=eq.<uuid> (200, 삭제된 행 배열. 0행이면 [])
- supabase/schema.sql의 todos_title_check 제약 (위반 시 400, code 23514)

흉내 내지 않는 것: RLS, 인증, 트랜잭션, 그 밖의 PostgREST 연산자.
이 대역의 결과는 "실제 PostgreSQL/Supabase 기준"이 아니다. 보고서에 그렇게 구분해 적는다.

실행: python testing/fake_postgrest.py --port 54321 --data <파일 경로>
Backend: SUPABASE_URL=http://127.0.0.1:54321 SUPABASE_SECRET_KEY=<아무 값> 으로 실행
"""
import argparse
import json
import os
import re
import threading
import uuid
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

TABLE_PATH = "/rest/v1/todos"
COLUMNS = ("id", "title", "completed", "created_at")


class Store:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.rows = []
        self.last_ts = None
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                self.rows = json.load(f)

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.rows, f, ensure_ascii=False)
        os.replace(tmp, self.path)

    def now(self):
        # created_at이 겹치지 않게 단조 증가시킨다 (PostgreSQL now()와 같은 형식).
        ts = datetime.now(timezone.utc)
        if self.last_ts and ts <= self.last_ts:
            ts = self.last_ts + timedelta(microseconds=1)
        self.last_ts = ts
        return ts.isoformat(timespec="microseconds")


def check_title(title):
    # schema.sql: CHECK (title ~ '\S' AND char_length(title) <= 200)
    return isinstance(title, str) and re.search(r"\S", title) is not None and len(title) <= 200


def parse_filters(query):
    filters = []
    for col, values in query.items():
        if col in ("select", "order"):
            continue
        for v in values:
            if not v.startswith("eq."):
                raise ValueError(f"unsupported filter {col}={v}")
            filters.append((col, v[3:]))
    return filters


def make_handler(store):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # 조용히
            pass

        def _send(self, status, body):
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _error(self, status, code, message):
            self._send(status, {"code": code, "message": message, "details": None, "hint": None})

        def _parse(self):
            url = urlparse(self.path)
            if url.path != TABLE_PATH:
                self._error(404, "PGRST205", f"unknown path {url.path}")
                return None
            return parse_qs(url.query)

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"null")

        def _matching(self, query):
            filters = parse_filters(query)
            return [r for r in store.rows if all(str(r.get(c)) == v for c, v in filters)]

        def do_GET(self):
            query = self._parse()
            if query is None:
                return
            with store.lock:
                rows = [dict(r) for r in self._matching(query)]
            order = ",".join(query.get("order", []))
            for term in reversed([t for t in order.split(",") if t]):
                col, _, direction = term.partition(".")
                rows.sort(key=lambda r: r[col], reverse=direction.startswith("desc"))
            self._send(200, rows)

        def do_POST(self):
            query = self._parse()
            if query is None:
                return
            payload = self._body()
            items = payload if isinstance(payload, list) else [payload]
            with store.lock:
                created = []
                for item in items:
                    if not check_title(item.get("title")):
                        return self._error(400, "23514", 'new row for relation "todos" violates check constraint "todos_title_check"')
                    created.append({
                        "id": str(uuid.uuid4()),
                        "title": item["title"],
                        "completed": bool(item.get("completed", False)),
                        "created_at": store.now(),
                    })
                store.rows.extend(created)
                store.save()
            self._send(201, created)

        def do_PATCH(self):
            query = self._parse()
            if query is None:
                return
            values = {k: v for k, v in self._body().items() if k in COLUMNS and k != "id"}
            if "title" in values and not check_title(values["title"]):
                return self._error(400, "23514", 'new row for relation "todos" violates check constraint "todos_title_check"')
            with store.lock:
                hit = self._matching(query)
                for r in hit:
                    r.update(values)
                store.save()
                self._send(200, [dict(r) for r in hit])

        def do_DELETE(self):
            query = self._parse()
            if query is None:
                return
            with store.lock:
                hit = self._matching(query)
                store.rows = [r for r in store.rows if r not in hit]
                store.save()
                self._send(200, [dict(r) for r in hit])

    return Handler


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=54321)
    p.add_argument("--data", required=True, help="행을 저장할 JSON 파일 경로")
    args = p.parse_args()
    store = Store(args.data)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(store))
    print(f"fake PostgREST on http://127.0.0.1:{args.port} (data: {args.data})", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()

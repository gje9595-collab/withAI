import logging
import os
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Annotated, Literal
from uuid import UUID

import httpx
from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from postgrest.exceptions import APIError
from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints, field_validator
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()

logger = logging.getLogger(__name__)

REQUIRED_ENV = ("SUPABASE_URL", "SUPABASE_SECRET_KEY")


@asynccontextmanager
async def lifespan(app):
    # B14: 설정 누락을 첫 요청이 아니라 기동 시점에 알린다. 값은 출력하지 않고 이름만 알린다.
    missing = [name for name in REQUIRED_ENV if not os.environ.get(name)]
    if missing:
        raise RuntimeError(f"Missing required environment variables: {', '.join(missing)}")
    yield


app = FastAPI(lifespan=lifespan)


# B06: 처리되지 않은 예외를 CORS 미들웨어 "안쪽"에서 JSON 500으로 바꾼다.
# (add_middleware는 나중에 등록한 것이 바깥이므로 반드시 CORS보다 먼저 등록)
@app.middleware("http")
async def unhandled_error_to_json(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception:
        logger.exception("Unhandled error: %s %s", request.method, request.url.path)
        return JSONResponse({"detail": "Internal Server Error"}, status_code=500)


# B12: 허용 origin을 설정으로 분리. 기본값은 기존 값 + 127.0.0.1:5173
CORS_ORIGINS = [
    origin.strip()
    for origin in (os.environ.get("CORS_ORIGINS") or "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if origin.strip()
]
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])


# B06: DB 연결 실패(연결·타임아웃) → 503
@app.exception_handler(httpx.HTTPError)
async def db_unavailable(request: Request, exc: httpx.HTTPError):
    logger.error("Database unavailable: %s %s: %r", request.method, request.url.path, exc)
    return JSONResponse({"detail": "Database unavailable"}, status_code=503)


# B06: PostgREST 오류 → 500. 원본 메시지는 로그로만 남긴다.
@app.exception_handler(APIError)
async def db_error(request: Request, exc: APIError):
    logger.error("Database error: %s %s: %r", request.method, request.url.path, exc)
    return JSONResponse({"detail": "Database error"}, status_code=500)


@lru_cache
def repo():
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SECRET_KEY"]).table("todos")


# B01, B04, B05: POST·PATCH가 공유하는 제목 규칙 (앞뒤 공백 제거 후 1~200자)
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class Create(BaseModel):
    model_config = ConfigDict(extra="forbid")  # B10 (D5)
    title: Title


class Patch(BaseModel):
    model_config = ConfigDict(extra="forbid")  # B10 (D5)
    title: Title | None = None
    completed: StrictBool | None = None        # B10 (D6)

    # B08: 명시적 null은 "필드 생략"이 아니라 잘못된 값으로 거부한다.
    @field_validator("title", "completed", mode="before")
    @classmethod
    def reject_null(cls, value):
        if value is None:
            raise ValueError("must not be null")
        return value


# B09: 응답 계약. 입력용 Title 제약은 쓰지 않는다 (기존 불량 행이 있어도 GET이 깨지지 않도록).
class Todo(BaseModel):
    id: UUID
    title: str
    completed: bool
    created_at: str  # DB가 준 문자열을 그대로 내보낸다


class DeleteResult(BaseModel):
    ok: Literal[True]


DB_ERRORS = {503: {"description": "Database unavailable"}}
NOT_FOUND = {404: {"description": "Not Found"}}


@app.get('/api/todos', response_model=list[Todo], responses=DB_ERRORS)
def get(db=Depends(repo)):
    # B15: created_at 동률일 때 순서를 고정하는 보조 정렬
    return db.select('*').order('created_at').order('id').execute().data


@app.post('/api/todos', status_code=201, response_model=Todo, responses=DB_ERRORS)
def create(body: Create, db=Depends(repo)):
    rows = db.insert(dict(title=body.title, completed=False)).execute().data
    if not rows:  # B13
        raise HTTPException(500, 'Insert returned no row')
    return rows[0]


@app.patch('/api/todos/{key}', response_model=Todo, responses={**NOT_FOUND, **DB_ERRORS})
def update(key: UUID, body: Patch, db=Depends(repo)):
    values = body.model_dump(exclude_unset=True)
    if not values: raise HTTPException(422, 'Empty patch')
    rows = db.update(values).eq('id',str(key)).execute().data
    if not rows: raise HTTPException(404)  # B02
    return rows[0]


@app.delete('/api/todos/{key}', response_model=DeleteResult, responses={**NOT_FOUND, **DB_ERRORS})
def delete(key: UUID, db=Depends(repo)):
    rows = db.delete().eq('id',str(key)).execute().data
    if not rows: raise HTTPException(404)
    return {'ok': True}

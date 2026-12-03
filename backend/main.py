"""앱 조립과 라우터.

모듈 구성
- settings.py   환경변수, CORS origin, 기동 시 검증(lifespan)
- errors.py     예외 → JSON 응답 (미들웨어·핸들러)
- schemas.py    요청·응답 스키마
- repository.py 데이터 접근 (TodoRepository)

테스트가 이 모듈에서 직접 쓰는 이름(app, repo, get, create, Create, Patch)을 유지한다.
"""
import os
from functools import lru_cache
from uuid import UUID

from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from supabase import create_client

from errors import install_error_handlers
from repository import TodoRepository
from schemas import Create, DeleteResult, Patch, Title, Todo  # noqa: F401 (기존 공개 이름 재노출)
from settings import CORS_ORIGINS, REQUIRED_ENV, lifespan  # noqa: F401

app = FastAPI(lifespan=lifespan)
install_error_handlers(app)  # CORS보다 먼저 (errors.install_error_handlers 참고)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])


@lru_cache
def repo():
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SECRET_KEY"]).table("todos")


DB_ERRORS = {503: {"description": "Database unavailable"}}
NOT_FOUND = {404: {"description": "Not Found"}}


def found_or_404(row):
    if row is None:
        raise HTTPException(404)  # B02 (PATCH), DELETE
    return row


@app.get('/api/todos', response_model=list[Todo], responses=DB_ERRORS)
def get(db=Depends(repo)):
    return TodoRepository(db).list()


@app.post('/api/todos', status_code=201, response_model=Todo, responses=DB_ERRORS)
def create(body: Create, db=Depends(repo)):
    row = TodoRepository(db).create(body.title)
    if row is None:  # B13
        raise HTTPException(500, 'Insert returned no row')
    return row


@app.patch('/api/todos/{key}', response_model=Todo, responses={**NOT_FOUND, **DB_ERRORS})
def update(key: UUID, body: Patch, db=Depends(repo)):
    values = body.model_dump(exclude_unset=True)
    if not values: raise HTTPException(422, 'Empty patch')
    return found_or_404(TodoRepository(db).update(key, values))


@app.delete('/api/todos/{key}', response_model=DeleteResult, responses={**NOT_FOUND, **DB_ERRORS})
def delete(key: UUID, db=Depends(repo)):
    found_or_404(TodoRepository(db).delete(key))
    return {'ok': True}

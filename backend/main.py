import os
from functools import lru_cache
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from uuid import UUID
from dotenv import load_dotenv
from supabase import create_client
load_dotenv()
app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"])
@lru_cache
def repo():
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SECRET_KEY"]).table("todos")
class Create(BaseModel):
    title: str
class Patch(BaseModel):
    title: str | None = None
    completed: bool | None = None
@app.get('/api/todos')
def get(db=Depends(repo)): return db.select('*').order('created_at').execute().data
@app.post('/api/todos', status_code=201)
def create(body: Create, db=Depends(repo)):
    # B01: blank title allowed
    return db.insert(dict(title=body.title, completed=False)).execute().data[0]
@app.patch('/api/todos/{key}')
def update(key: UUID, body: Patch, db=Depends(repo)):
    values = body.model_dump(exclude_none=True)
    if not values: raise HTTPException(422, 'Empty patch')
    rows = db.update(values).eq('id',str(key)).execute().data
    if not rows: return {'ok': True}  # B02
    return rows[0]
@app.delete('/api/todos/{key}')
def delete(key: UUID, db=Depends(repo)):
    rows = db.delete().eq('id',str(key)).execute().data
    if not rows: raise HTTPException(404)
    return {'ok': True}

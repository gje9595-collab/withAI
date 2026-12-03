"""설정: 환경변수 로드, 필수 값 검증(B14), CORS 허용 origin(B12)."""
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv

load_dotenv()

REQUIRED_ENV = ("SUPABASE_URL", "SUPABASE_SECRET_KEY")

# B12: 허용 origin을 설정으로 분리. 기본값은 기존 값 + 127.0.0.1:5173
CORS_ORIGINS = [
    origin.strip()
    for origin in (os.environ.get("CORS_ORIGINS") or "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if origin.strip()
]


@asynccontextmanager
async def lifespan(app):
    # B14: 설정 누락을 첫 요청이 아니라 기동 시점에 알린다. 값은 출력하지 않고 이름만 알린다.
    missing = [name for name in REQUIRED_ENV if not os.environ.get(name)]
    if missing:
        raise RuntimeError(f"Missing required environment variables: {', '.join(missing)}")
    yield

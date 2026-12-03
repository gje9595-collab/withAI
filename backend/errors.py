"""오류 처리: 처리되지 않은 예외와 DB 오류를 JSON 응답으로 바꾼다 (B06, B13)."""
import logging

import httpx
from fastapi import Request
from fastapi.responses import JSONResponse
from postgrest.exceptions import APIError

logger = logging.getLogger(__name__)


async def unhandled_error_to_json(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception:
        logger.exception("Unhandled error: %s %s", request.method, request.url.path)
        return JSONResponse({"detail": "Internal Server Error"}, status_code=500)


# DB 연결 실패(연결·타임아웃) → 503
async def db_unavailable(request: Request, exc: httpx.HTTPError):
    logger.error("Database unavailable: %s %s: %r", request.method, request.url.path, exc)
    return JSONResponse({"detail": "Database unavailable"}, status_code=503)


# PostgREST 오류 → 500. 원본 메시지는 로그로만 남긴다.
async def db_error(request: Request, exc: APIError):
    logger.error("Database error: %s %s: %r", request.method, request.url.path, exc)
    return JSONResponse({"detail": "Database error"}, status_code=500)


def install_error_handlers(app):
    """반드시 CORSMiddleware를 등록하기 **전에** 호출한다.

    add_middleware는 나중에 등록한 것이 바깥이므로, 이 미들웨어가 CORS 안쪽에 있어야
    오류 응답에도 CORS 헤더가 붙는다 (fix-plan K2).
    """
    app.middleware("http")(unhandled_error_to_json)
    app.add_exception_handler(httpx.HTTPError, db_unavailable)
    app.add_exception_handler(APIError, db_error)

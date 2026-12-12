from starlette.requests import Request
from starlette.responses import JSONResponse

from app.db import SessionLocal
from app.models import User
from app.services.jwt_tokens import decode_access_token

PUBLIC_PREFIXES = (
    "/health",
    "/auth/",
    "/docs",
    "/openapi.json",
    "/redoc",
)


async def auth_middleware(request: Request, call_next):
    path = request.url.path
    if request.method == "OPTIONS" or any(path == p or path.startswith(p) for p in PUBLIC_PREFIXES):
        return await call_next(request)

    token = None
    auth = request.headers.get("Authorization") or ""
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()

    if not token:
        return JSONResponse(status_code=401, content={"detail": "请先登录"})

    uid = decode_access_token(token)
    if uid is None:
        return JSONResponse(status_code=401, content={"detail": "登录已过期，请重新登录"})

    db = SessionLocal()
    try:
        user = db.get(User, uid)
    finally:
        db.close()

    if user is None:
        return JSONResponse(status_code=401, content={"detail": "用户不存在"})

    request.state.user = user
    return await call_next(request)
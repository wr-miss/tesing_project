from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.services.jwt_tokens import decode_access_token

Actor = Annotated[str, "当前操作者展示名"]


def _bearer_token(request: Request) -> str | None:
    auth = request.headers.get("Authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return None


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """认证用户：优先用 auth 中间件写入的 request.state.user。"""
    cached = getattr(request.state, "user", None)
    if isinstance(cached, User):
        return cached
    token = _bearer_token(request)
    if not token:
        raise HTTPException(401, "请先登录")
    uid = decode_access_token(token)
    if uid is None:
        raise HTTPException(401, "登录已过期，请重新登录")
    user = db.get(User, uid)
    if user is None:
        raise HTTPException(401, "用户不存在")
    request.state.user = user
    return user


def require_user(user: User = Depends(get_current_user)) -> User:
    return user


def actor(user: User = Depends(require_user)) -> str:
    return user.display_name or user.login
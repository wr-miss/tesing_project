from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.deps import require_user
from app.models import User
from app.services.access import claim_projects_without_members
from app.services import login_limiter
from app.services.jwt_tokens import create_access_token
from app.services.passwords import hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterIn(BaseModel):
    login: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    displayName: str | None = Field(default=None, max_length=64)


class LoginIn(BaseModel):
    login: str
    password: str


class ProfilePatch(BaseModel):
    displayName: str = Field(min_length=1, max_length=64)


def _user_out(u: User) -> dict:
    return {"id": u.id, "login": u.login, "displayName": u.display_name}


@router.post("/register", status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    if not settings.allow_register:
        raise HTTPException(403, "已关闭自助注册，请联系管理员")
    login = body.login.strip()
    if db.query(User.id).filter(User.login == login).first():
        raise HTTPException(409, "登录名已被占用")
    display = (body.displayName or login).strip() or login
    user = User(login=login, password_hash=hash_password(body.password), display_name=display)
    db.add(user)
    db.flush()
    claim_projects_without_members(db, user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id)
    return {"accessToken": token, "tokenType": "bearer", "user": _user_out(user)}


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    key = f"{body.login.strip().lower()}|{request.client.host if request.client else '-'}"
    if login_limiter.is_blocked(key):
        raise HTTPException(429, "登录失败次数过多，请稍后再试")
    user = db.query(User).filter(User.login == body.login.strip()).first()
    if not user or not verify_password(body.password, user.password_hash):
        login_limiter.record_failure(key)
        raise HTTPException(401, "登录名或密码错误")
    login_limiter.reset(key)
    token = create_access_token(user.id)
    return {"accessToken": token, "tokenType": "bearer", "user": _user_out(user)}


@router.get("/me")
def me(user: User = Depends(require_user)):
    return _user_out(user)


@router.patch("/me")
def patch_me(body: ProfilePatch, db: Session = Depends(get_db), user: User = Depends(require_user)):
    user.display_name = body.displayName.strip()
    db.commit()
    db.refresh(user)
    return _user_out(user)
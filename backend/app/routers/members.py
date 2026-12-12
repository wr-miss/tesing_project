from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import require_user
from app.models import Project, ProjectMember, User
from app.services.access import add_member, require_role, user_role

router = APIRouter(tags=["members"])


class MemberIn(BaseModel):
    login: str = Field(min_length=2, max_length=64)
    role: str = Field(pattern="^(view|edit|manage)$")


class MemberOut(BaseModel):
    userId: int
    login: str
    displayName: str
    role: str


def _get_project(db: Session, project_id: int) -> Project:
    p = db.get(Project, project_id)
    if not p or p.deleted_at:
        raise HTTPException(404, "project not found")
    return p


@router.get("/projects/{project_id}/members")
def list_members(
    project_id: int, db: Session = Depends(get_db), user: User = Depends(require_user)
):
    _get_project(db, project_id)
    require_role(db, user, project_id, "view")
    rows = (
        db.query(ProjectMember, User)
        .join(User, User.id == ProjectMember.user_id)
        .filter(ProjectMember.project_id == project_id)
        .order_by(ProjectMember.id)
        .all()
    )
    return [
        MemberOut(
            userId=u.id,
            login=u.login,
            displayName=u.display_name,
            role=m.role,
        ).model_dump()
        for m, u in rows
    ]


@router.get("/projects/{project_id}/my-role")
def my_role(project_id: int, db: Session = Depends(get_db), user: User = Depends(require_user)):
    _get_project(db, project_id)
    role = user_role(db, user.id, project_id)
    if role is None:
        raise HTTPException(403, "无权访问该项目")
    return {"role": role}


@router.put("/projects/{project_id}/members", status_code=201)
def upsert_member(
    project_id: int,
    body: MemberIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    _get_project(db, project_id)
    require_role(db, user, project_id, "manage")
    target = db.query(User).filter(User.login == body.login.strip()).first()
    if not target:
        raise HTTPException(404, "用户不存在，请先让对方注册账户")
    add_member(db, project_id, target.id, body.role)
    db.commit()
    return {
        "userId": target.id,
        "login": target.login,
        "displayName": target.display_name,
        "role": body.role,
    }


@router.delete("/projects/{project_id}/members/{user_id}")
def remove_member(
    project_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    _get_project(db, project_id)
    require_role(db, user, project_id, "manage")
    if user_id == user.id:
        raise HTTPException(400, "不能移除自己的项目权限")
    row = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == user_id)
        .first()
    )
    if not row:
        raise HTTPException(404, "成员不存在")
    db.delete(row)
    db.commit()
    return {"ok": True}
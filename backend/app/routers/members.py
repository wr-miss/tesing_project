from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import require_user
from app.models import Project, ProjectMember, User
from app.services.access import (
    legacy_role_from_permissions,
    require_permission,
    user_permissions,
)
from app.services.project_groups import (
    ensure_system_groups,
    set_member_groups,
    user_groups_for_member,
)
from app.services.access import user_has_project_access

router = APIRouter(tags=["members"])


class MemberIn(BaseModel):
    login: str = Field(min_length=2, max_length=64)
    groupIds: list[int] | None = None
    role: str | None = Field(default=None, pattern="^(view|edit|manage)$")

    @model_validator(mode="after")
    def require_groups_or_role(self):
        if not self.groupIds and not self.role:
            raise ValueError("需要 groupIds 或 role")
        return self


class MemberOut(BaseModel):
    userId: int
    login: str
    displayName: str
    groupIds: list[int]
    groupNames: list[str]
    role: str
    permissions: list[str]


def _get_project(db: Session, project_id: int) -> Project:
    p = db.get(Project, project_id)
    if not p or p.deleted_at:
        raise HTTPException(404, "project not found")
    return p


def _member_out(db: Session, m: ProjectMember, u: User) -> MemberOut:
    groups = user_groups_for_member(db, u.id, m.project_id)
    perms = user_permissions(db, u.id, m.project_id)
    return MemberOut(
        userId=u.id,
        login=u.login,
        displayName=u.display_name,
        groupIds=[g.id for g in groups],
        groupNames=[g.name for g in groups],
        role=legacy_role_from_permissions(perms),
        permissions=sorted(perms),
    )


@router.get("/projects/{project_id}/members")
def list_members(
    project_id: int, db: Session = Depends(get_db), user: User = Depends(require_user)
):
    _get_project(db, project_id)
    require_permission(db, user, project_id, "project:read")
    rows = (
        db.query(ProjectMember, User)
        .join(User, User.id == ProjectMember.user_id)
        .filter(ProjectMember.project_id == project_id)
        .order_by(ProjectMember.id)
        .all()
    )
    return [_member_out(db, m, u).model_dump() for m, u in rows]


@router.get("/projects/{project_id}/my-permissions")
def my_permissions(
    project_id: int, db: Session = Depends(get_db), user: User = Depends(require_user)
):
    _get_project(db, project_id)
    if not user_has_project_access(db, user.id, project_id):
        raise HTTPException(403, "无权访问该项目")
    perms = user_permissions(db, user.id, project_id)
    groups = user_groups_for_member(db, user.id, project_id)
    return {
        "permissions": sorted(perms),
        "role": legacy_role_from_permissions(perms),
        "groups": [{"id": g.id, "name": g.name} for g in groups],
    }


@router.get("/projects/{project_id}/my-role")
def my_role(project_id: int, db: Session = Depends(get_db), user: User = Depends(require_user)):
    _get_project(db, project_id)
    if not user_has_project_access(db, user.id, project_id):
        raise HTTPException(403, "无权访问该项目")
    perms = user_permissions(db, user.id, project_id)
    return {"role": legacy_role_from_permissions(perms), "permissions": sorted(perms)}


@router.put("/projects/{project_id}/members", status_code=201)
def upsert_member(
    project_id: int,
    body: MemberIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    _get_project(db, project_id)
    require_permission(db, user, project_id, "member:manage")
    target = db.query(User).filter(User.login == body.login.strip()).first()
    if not target:
        raise HTTPException(404, "用户不存在，请先让对方注册账户")
    from app.permissions_catalog import legacy_role_to_group_name

    groups_map = ensure_system_groups(db, project_id)
    group_ids = list(body.groupIds or [])
    if not group_ids and body.role:
        gname = legacy_role_to_group_name(body.role)
        group_ids = [groups_map[gname].id]
    row = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == target.id)
        .first()
    )
    if not row:
        row = ProjectMember(project_id=project_id, user_id=target.id, role=body.role or "edit")
        db.add(row)
        db.flush()
    set_member_groups(db, project_id, target.id, group_ids)
    perms_after = user_permissions(db, target.id, project_id)
    if not perms_after:
        raise HTTPException(400, "至少选择一个有效用户组")
    row.role = legacy_role_from_permissions(perms_after)
    db.commit()
    return _member_out(db, row, target).model_dump()


@router.delete("/projects/{project_id}/members/{user_id}")
def remove_member(
    project_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    _get_project(db, project_id)
    require_permission(db, user, project_id, "member:manage")
    if user_id == user.id:
        raise HTTPException(400, "不能移除自己的项目权限")
    row = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == user_id)
        .first()
    )
    if not row:
        raise HTTPException(404, "成员不存在")
    set_member_groups(db, project_id, user_id, [])
    db.delete(row)
    db.commit()
    return {"ok": True}
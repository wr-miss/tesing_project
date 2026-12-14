"""项目与权限 — 用户组（参考 MeterSphere 项目内用户组）。"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import require_user
from app.models import Project, ProjectMemberGroup, ProjectUserGroup, User
from app.permissions_catalog import ALL_PERMISSION_KEYS, catalog_for_api, permissions_to_json
from app.permissions_catalog import permissions_from_json
from app.services.access import require_permission

router = APIRouter(tags=["permission-groups"])


class GroupOut(BaseModel):
    id: int
    name: str
    isSystem: bool
    permissions: list[str]
    memberCount: int


class GroupCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)


class GroupPermissionsIn(BaseModel):
    permissions: list[str]


def _project(db: Session, project_id: int) -> Project:
    p = db.get(Project, project_id)
    if not p or p.deleted_at:
        raise HTTPException(404, "project not found")
    return p


def _group_row(db: Session, project_id: int, group_id: int) -> ProjectUserGroup:
    g = db.get(ProjectUserGroup, group_id)
    if not g or g.project_id != project_id:
        raise HTTPException(404, "用户组不存在")
    return g


@router.get("/permissions/catalog")
def permission_catalog():
    return catalog_for_api()


@router.get("/projects/{project_id}/permission-groups")
def list_groups(
    project_id: int, db: Session = Depends(get_db), user: User = Depends(require_user)
):
    _project(db, project_id)
    require_permission(db, user, project_id, "project:read")
    rows = (
        db.query(ProjectUserGroup)
        .filter(ProjectUserGroup.project_id == project_id)
        .order_by(ProjectUserGroup.is_system.desc(), ProjectUserGroup.id)
        .all()
    )
    out: list[GroupOut] = []
    for g in rows:
        cnt = (
            db.query(ProjectMemberGroup.id)
            .filter(
                ProjectMemberGroup.project_id == project_id,
                ProjectMemberGroup.group_id == g.id,
            )
            .count()
        )
        out.append(
            GroupOut(
                id=g.id,
                name=g.name,
                isSystem=g.is_system,
                permissions=sorted(permissions_from_json(g.permissions)),
                memberCount=cnt,
            )
        )
    return [x.model_dump() for x in out]


@router.post("/projects/{project_id}/permission-groups", status_code=201)
def create_group(
    project_id: int,
    body: GroupCreateIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    _project(db, project_id)
    require_permission(db, user, project_id, "member:manage")
    name = body.name.strip()
    exists = (
        db.query(ProjectUserGroup.id)
        .filter(ProjectUserGroup.project_id == project_id, ProjectUserGroup.name == name)
        .first()
    )
    if exists:
        raise HTTPException(400, "同名用户组已存在")
    g = ProjectUserGroup(
        project_id=project_id,
        name=name,
        is_system=False,
        permissions=permissions_to_json(set()),
    )
    db.add(g)
    db.commit()
    db.refresh(g)
    return GroupOut(id=g.id, name=g.name, isSystem=False, permissions=[], memberCount=0).model_dump()


@router.put("/projects/{project_id}/permission-groups/{group_id}/permissions")
def set_group_permissions(
    project_id: int,
    group_id: int,
    body: GroupPermissionsIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    _project(db, project_id)
    require_permission(db, user, project_id, "member:manage")
    g = _group_row(db, project_id, group_id)
    allowed = {p for p in body.permissions if p in ALL_PERMISSION_KEYS}
    g.permissions = permissions_to_json(allowed)
    db.commit()
    return {"id": g.id, "permissions": sorted(allowed)}


@router.delete("/projects/{project_id}/permission-groups/{group_id}")
def delete_group(
    project_id: int,
    group_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    _project(db, project_id)
    require_permission(db, user, project_id, "member:manage")
    g = _group_row(db, project_id, group_id)
    if g.is_system:
        raise HTTPException(400, "预置用户组不可删除")
    db.query(ProjectMemberGroup).filter(
        ProjectMemberGroup.project_id == project_id,
        ProjectMemberGroup.group_id == group_id,
    ).delete()
    db.delete(g)
    db.commit()
    return {"ok": True}
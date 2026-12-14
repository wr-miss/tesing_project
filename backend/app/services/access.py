"""项目权限：用户组权限并集 + 兼容旧 view/edit/manage 门槛。"""

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import (
    Case,
    Checkpoint,
    Project,
    ProjectMember,
    ProjectMemberGroup,
    ProjectUserGroup,
    Requirement,
    Scene,
    User,
)
from app.permissions_catalog import permissions_from_json
from app.services.project_groups import user_permission_set

_LEGACY_MIN_PERM = {
    "view": "project:read",
    "edit": "case:write",
    "manage": "member:manage",
}


def user_has_project_access(db: Session, user_id: int, project_id: int) -> bool:
    member = (
        db.query(ProjectMember.id)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == user_id)
        .first()
    )
    return member is not None


def user_permissions(db: Session, user_id: int, project_id: int) -> set[str]:
    if not user_has_project_access(db, user_id, project_id):
        return set()
    return user_permission_set(db, user_id, project_id)


def require_permission(db: Session, user: User, project_id: int, permission: str) -> set[str]:
    perms = user_permissions(db, user.id, project_id)
    if permission not in perms:
        raise HTTPException(403, "无权操作该项目")
    return perms


def require_role(db: Session, user: User, project_id: int, minimum: str) -> str:
    """兼容旧三档门槛；返回合成的 legacy role 供少数 API 响应使用。"""
    perm = _LEGACY_MIN_PERM.get(minimum, minimum)
    perms = require_permission(db, user, project_id, perm)
    if "member:manage" in perms:
        return "manage"
    if "case:write" in perms:
        return "edit"
    return "view"


def legacy_role_from_permissions(perms: set[str]) -> str:
    if "member:manage" in perms:
        return "manage"
    if "case:write" in perms:
        return "edit"
    return "view"


def user_role(db: Session, user_id: int, project_id: int) -> str | None:
    if not user_has_project_access(db, user_id, project_id):
        return None
    return legacy_role_from_permissions(user_permissions(db, user_id, project_id))


def require_any_permission(db: Session, user: User, permission: str) -> None:
    links = (
        db.query(ProjectUserGroup.permissions)
        .join(ProjectMemberGroup, ProjectMemberGroup.group_id == ProjectUserGroup.id)
        .filter(ProjectMemberGroup.user_id == user.id)
        .all()
    )
    for (raw,) in links:
        if permission in permissions_from_json(raw):
            return
    raise HTTPException(403, "需要相应权限")


def require_any_manage(db: Session, user: User) -> None:
    require_any_permission(db, user, "project:manage")


def add_member(db: Session, project_id: int, user_id: int, role: str) -> ProjectMember:
    from app.services.project_groups import ensure_system_groups, legacy_role_to_group_name, set_member_groups

    row = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == user_id)
        .first()
    )
    if not row:
        row = ProjectMember(project_id=project_id, user_id=user_id, role=role)
        db.add(row)
        db.flush()
    else:
        row.role = role
    groups = ensure_system_groups(db, project_id)
    gname = legacy_role_to_group_name(role)
    grp = groups.get(gname)
    if grp:
        set_member_groups(db, project_id, user_id, [grp.id])
    return row


def claim_projects_without_members(db: Session, user: User) -> int:
    orphan_ids = [
        row[0]
        for row in db.query(Project.id)
        .outerjoin(ProjectMember, ProjectMember.project_id == Project.id)
        .filter(Project.deleted_at.is_(None))
        .group_by(Project.id)
        .having(func.count(ProjectMember.id) == 0)
        .all()
    ]
    for pid in orphan_ids:
        add_member(db, pid, user.id, "manage")
    if orphan_ids:
        db.flush()
    return len(orphan_ids)


def project_id_for_requirement(db: Session, requirement_id: int) -> int:
    req = db.get(Requirement, requirement_id)
    if not req or req.deleted_at:
        raise HTTPException(404, "requirement not found")
    return req.project_id


def project_id_for_scene(db: Session, scene_id: int) -> int:
    sc = db.get(Scene, scene_id)
    if not sc or sc.deleted_at:
        raise HTTPException(404, "scene not found")
    if sc.project_id is not None:
        return sc.project_id
    return project_id_for_requirement(db, sc.requirement_id)


def project_id_for_checkpoint(db: Session, checkpoint_id: int) -> int:
    cp = db.get(Checkpoint, checkpoint_id)
    if not cp or cp.deleted_at:
        raise HTTPException(404, "checkpoint not found")
    return project_id_for_scene(db, cp.scene_id)


def project_id_for_case(db: Session, case_id: int) -> int:
    c = db.get(Case, case_id)
    if not c or c.deleted_at:
        raise HTTPException(404, "case not found")
    return project_id_for_checkpoint(db, c.checkpoint_id)


def project_id_for_entity(db: Session, entity_type: str, entity_id: int) -> int:
    if entity_type == "scene":
        return project_id_for_scene(db, entity_id)
    if entity_type == "checkpoint":
        return project_id_for_checkpoint(db, entity_id)
    if entity_type == "case":
        return project_id_for_case(db, entity_id)
    raise HTTPException(400, "invalid entityType")
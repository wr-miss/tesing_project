"""项目级查看 / 编辑 / 管理权限。"""

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import (
    Case,
    Checkpoint,
    Project,
    ProjectMember,
    Requirement,
    Scene,
    User,
)

ROLE_RANK = {"view": 1, "edit": 2, "manage": 3}


def user_role(db: Session, user_id: int, project_id: int) -> str | None:
    row = (
        db.query(ProjectMember.role)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == user_id)
        .first()
    )
    return row[0] if row else None


def require_role(db: Session, user: User, project_id: int, minimum: str) -> str:
    role = user_role(db, user.id, project_id)
    if role is None or ROLE_RANK.get(role, 0) < ROLE_RANK[minimum]:
        raise HTTPException(403, "无权操作该项目")
    return role


def require_any_manage(db: Session, user: User) -> None:
    ok = (
        db.query(ProjectMember.id)
        .filter(ProjectMember.user_id == user.id, ProjectMember.role == "manage")
        .first()
    )
    if not ok:
        raise HTTPException(403, "需要至少一个项目的管理员权限")


def add_member(db: Session, project_id: int, user_id: int, role: str) -> ProjectMember:
    row = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == user_id)
        .first()
    )
    if row:
        row.role = role
        return row
    row = ProjectMember(project_id=project_id, user_id=user_id, role=role)
    db.add(row)
    return row


def claim_projects_without_members(db: Session, user: User) -> int:
    """仅为「该项目尚无任何成员」的项目建立管理员（按项目粒度，不波及其他项目）。

    用于注册后接管 seed/迁移留下的空成员项目；**不会**因为别的项目已有成员就把全部项目赋给当前用户。
    """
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
"""项目用户组：预置组、迁移 legacy role、权限并集。"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import Project, ProjectMember, ProjectMemberGroup, ProjectUserGroup
from app.permissions_catalog import (
    SYSTEM_GROUP_NAMES_IN_ORDER,
    legacy_role_to_group_name,
    permissions_from_json,
    permissions_to_json,
    preset_permissions_for_name,
)


def ensure_system_groups(db: Session, project_id: int) -> dict[str, ProjectUserGroup]:
    """确保三个预置用户组存在，返回 name -> row。"""
    out: dict[str, ProjectUserGroup] = {}
    for name in SYSTEM_GROUP_NAMES_IN_ORDER:
        row = (
            db.query(ProjectUserGroup)
            .filter(ProjectUserGroup.project_id == project_id, ProjectUserGroup.name == name)
            .first()
        )
        perms = preset_permissions_for_name(name)
        if not row:
            row = ProjectUserGroup(
                project_id=project_id,
                name=name,
                is_system=True,
                permissions=permissions_to_json(perms),
            )
            db.add(row)
            db.flush()
        out[name] = row
    return out


def migrate_member_roles_to_groups(db: Session) -> int:
    """把仅有 project_members.role、尚无用户组绑定的成员迁到预置组。"""
    members = db.query(ProjectMember).all()
    changed = 0
    for m in members:
        has_link = (
            db.query(ProjectMemberGroup.id)
            .filter(
                ProjectMemberGroup.project_id == m.project_id,
                ProjectMemberGroup.user_id == m.user_id,
            )
            .first()
        )
        if has_link:
            continue
        groups = ensure_system_groups(db, m.project_id)
        gname = legacy_role_to_group_name(m.role)
        grp = groups.get(gname) or groups[list(groups.keys())[0]]
        db.add(
            ProjectMemberGroup(
                project_id=m.project_id, user_id=m.user_id, group_id=grp.id
            )
        )
        changed += 1
    if changed:
        db.flush()
    return changed


def user_permission_set(db: Session, user_id: int, project_id: int) -> set[str]:
    rows = (
        db.query(ProjectUserGroup.permissions)
        .join(ProjectMemberGroup, ProjectMemberGroup.group_id == ProjectUserGroup.id)
        .filter(
            ProjectMemberGroup.project_id == project_id,
            ProjectMemberGroup.user_id == user_id,
        )
        .all()
    )
    perms: set[str] = set()
    for (raw,) in rows:
        perms |= permissions_from_json(raw)
    return perms


def user_groups_for_member(
    db: Session, user_id: int, project_id: int
) -> list[ProjectUserGroup]:
    return (
        db.query(ProjectUserGroup)
        .join(ProjectMemberGroup, ProjectMemberGroup.group_id == ProjectUserGroup.id)
        .filter(
            ProjectMemberGroup.project_id == project_id,
            ProjectMemberGroup.user_id == user_id,
        )
        .order_by(ProjectUserGroup.id)
        .all()
    )


def set_member_groups(db: Session, project_id: int, user_id: int, group_ids: list[int]) -> None:
    db.query(ProjectMemberGroup).filter(
        ProjectMemberGroup.project_id == project_id,
        ProjectMemberGroup.user_id == user_id,
    ).delete()
    if not group_ids:
        return
    valid = {
        row[0]
        for row in db.query(ProjectUserGroup.id)
        .filter(
            ProjectUserGroup.project_id == project_id,
            ProjectUserGroup.id.in_(group_ids),
        )
        .all()
    }
    for gid in group_ids:
        if gid not in valid:
            continue
        db.add(ProjectMemberGroup(project_id=project_id, user_id=user_id, group_id=gid))
    db.flush()


def ensure_groups_for_all_projects(db: Session) -> None:
    project_ids = [row[0] for row in db.query(Project.id).filter(Project.deleted_at.is_(None)).all()]
    for pid in project_ids:
        ensure_system_groups(db, pid)
    migrate_member_roles_to_groups(db)
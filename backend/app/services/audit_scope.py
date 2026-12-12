"""按项目 / 需求收窄审计查询（实体 id 散落在各表，用子查询拼 OR 条件）。"""

from __future__ import annotations

from sqlalchemy import and_, or_
from sqlalchemy.orm import Query, Session

from app.models import AuditLog, Case, Checkpoint, Requirement, Scene


def apply_audit_scope(
    q: Query,
    db: Session,
    *,
    requirement_id: int | None = None,
    project_id: int | None = None,
) -> Query:
    if requirement_id is not None:
        scene_ids = [
            r[0]
            for r in db.query(Scene.id).filter(Scene.requirement_id == requirement_id).all()
        ]
        cp_ids = [
            r[0]
            for r in db.query(Checkpoint.id)
            .join(Scene, Checkpoint.scene_id == Scene.id)
            .filter(Scene.requirement_id == requirement_id)
            .all()
        ]
        case_ids = [
            r[0]
            for r in db.query(Case.id)
            .join(Checkpoint, Case.checkpoint_id == Checkpoint.id)
            .join(Scene, Checkpoint.scene_id == Scene.id)
            .filter(Scene.requirement_id == requirement_id)
            .all()
        ]
        clauses = [and_(AuditLog.entity_type == "requirement", AuditLog.entity_id == requirement_id)]
        if scene_ids:
            clauses.append(and_(AuditLog.entity_type == "scene", AuditLog.entity_id.in_(scene_ids)))
        if cp_ids:
            clauses.append(
                and_(AuditLog.entity_type == "checkpoint", AuditLog.entity_id.in_(cp_ids))
            )
        if case_ids:
            clauses.append(and_(AuditLog.entity_type == "case", AuditLog.entity_id.in_(case_ids)))
        return q.filter(or_(*clauses))

    if project_id is not None:
        req_ids = [
            r[0]
            for r in db.query(Requirement.id).filter(Requirement.project_id == project_id).all()
        ]
        if not req_ids:
            return q.filter(AuditLog.id < 0)
        scene_ids = [
            r[0]
            for r in db.query(Scene.id).filter(Scene.requirement_id.in_(req_ids)).all()
        ]
        cp_ids = [
            r[0]
            for r in db.query(Checkpoint.id)
            .join(Scene, Checkpoint.scene_id == Scene.id)
            .filter(Scene.requirement_id.in_(req_ids))
            .all()
        ]
        case_ids = [
            r[0]
            for r in db.query(Case.id)
            .join(Checkpoint, Case.checkpoint_id == Checkpoint.id)
            .join(Scene, Checkpoint.scene_id == Scene.id)
            .filter(Scene.requirement_id.in_(req_ids))
            .all()
        ]
        clauses = [and_(AuditLog.entity_type == "project", AuditLog.entity_id == project_id)]
        clauses.append(and_(AuditLog.entity_type == "requirement", AuditLog.entity_id.in_(req_ids)))
        if scene_ids:
            clauses.append(and_(AuditLog.entity_type == "scene", AuditLog.entity_id.in_(scene_ids)))
        if cp_ids:
            clauses.append(
                and_(AuditLog.entity_type == "checkpoint", AuditLog.entity_id.in_(cp_ids))
            )
        if case_ids:
            clauses.append(and_(AuditLog.entity_type == "case", AuditLog.entity_id.in_(case_ids)))
        return q.filter(or_(*clauses))

    return q
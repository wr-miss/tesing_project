"""构建用例树：批量查结构 + 一次拉齐字段值，避免 per-node N+1。"""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.models import Case, Checkpoint, NodeFieldValue, Project, Requirement, Scene
from app.unique import iso_dt


def _get_alive(db: Session, model, id_: int, name: str):
    from fastapi import HTTPException

    obj = db.get(model, id_)
    if not obj or getattr(obj, "deleted_at", None):
        raise HTTPException(404, f"{name} not found")
    return obj


def _bulk_values_map(
    db: Session,
    *,
    scene_ids: list[int],
    checkpoint_ids: list[int],
    case_ids: list[int],
) -> dict[tuple[str, int], list[dict]]:
    clauses = []
    if scene_ids:
        clauses.append(
            and_(NodeFieldValue.entity_type == "scene", NodeFieldValue.entity_id.in_(scene_ids))
        )
    if checkpoint_ids:
        clauses.append(
            and_(
                NodeFieldValue.entity_type == "checkpoint",
                NodeFieldValue.entity_id.in_(checkpoint_ids),
            )
        )
    if case_ids:
        clauses.append(
            and_(NodeFieldValue.entity_type == "case", NodeFieldValue.entity_id.in_(case_ids))
        )
    out: dict[tuple[str, int], list[dict]] = defaultdict(list)
    if not clauses:
        return out
    for row in db.query(NodeFieldValue).filter(or_(*clauses)).all():
        out[(row.entity_type, row.entity_id)].append(
            {"fieldId": row.field_id, "value": row.value}
        )
    return out


def _v(vmap: dict[tuple[str, int], list[dict]], entity_type: str, entity_id: int) -> list[dict]:
    return vmap.get((entity_type, entity_id), [])


def build_requirement_tree(db: Session, requirement_id: int) -> dict:
    req = _get_alive(db, Requirement, requirement_id, "requirement")
    scenes = (
        db.query(Scene)
        .filter(Scene.requirement_id == requirement_id, Scene.deleted_at.is_(None))
        .order_by(Scene.sort, Scene.id)
        .all()
    )
    if not scenes:
        return {"requirement": {"id": req.id, "name": req.name}, "scenes": []}

    scene_ids = [s.id for s in scenes]
    checkpoints = (
        db.query(Checkpoint)
        .filter(Checkpoint.scene_id.in_(scene_ids), Checkpoint.deleted_at.is_(None))
        .order_by(Checkpoint.sort, Checkpoint.id)
        .all()
    )
    cp_ids = [cp.id for cp in checkpoints]
    cases = (
        db.query(Case)
        .filter(Case.checkpoint_id.in_(cp_ids), Case.deleted_at.is_(None))
        .order_by(Case.sort, Case.id)
        .all()
        if cp_ids
        else []
    )
    case_ids = [c.id for c in cases]
    vmap = _bulk_values_map(
        db, scene_ids=scene_ids, checkpoint_ids=cp_ids, case_ids=case_ids
    )

    cps_by_scene: dict[int, list[Checkpoint]] = defaultdict(list)
    for cp in checkpoints:
        cps_by_scene[cp.scene_id].append(cp)
    cases_by_cp: dict[int, list[Case]] = defaultdict(list)
    for c in cases:
        cases_by_cp[c.checkpoint_id].append(c)

    out_scenes = []
    for s in scenes:
        cp_out = []
        for cp in cps_by_scene.get(s.id, []):
            cp_out.append(
                {
                    "id": cp.id,
                    "name": cp.name,
                    "sort": cp.sort,
                    "createdAt": iso_dt(getattr(cp, "created_at", None)),
                    "updatedAt": iso_dt(getattr(cp, "updated_at", None)),
                    "values": _v(vmap, "checkpoint", cp.id),
                    "cases": [
                        {
                            "id": c.id,
                            "code": c.code,
                            "name": c.name,
                            "sort": c.sort,
                            "createdAt": iso_dt(getattr(c, "created_at", None)),
                            "updatedAt": iso_dt(getattr(c, "updated_at", None)),
                            "values": _v(vmap, "case", c.id),
                        }
                        for c in cases_by_cp.get(cp.id, [])
                    ],
                }
            )
        out_scenes.append(
            {
                "id": s.id,
                "code": s.code,
                "name": s.name,
                "sort": s.sort,
                "createdAt": iso_dt(getattr(s, "created_at", None)),
                "updatedAt": iso_dt(getattr(s, "updated_at", None)),
                "values": _v(vmap, "scene", s.id),
                "checkpoints": cp_out,
            }
        )
    return {"requirement": {"id": req.id, "name": req.name}, "scenes": out_scenes}


def build_project_tree(db: Session, project_id: int) -> dict:
    _get_alive(db, Project, project_id, "project")
    reqs = (
        db.query(Requirement)
        .filter(Requirement.project_id == project_id, Requirement.deleted_at.is_(None))
        .order_by(Requirement.id)
        .all()
    )
    if not reqs:
        return {"requirement": {"id": project_id, "name": "全部用例"}, "scenes": []}

    req_ids = [r.id for r in reqs]
    scenes = (
        db.query(Scene)
        .filter(Scene.requirement_id.in_(req_ids), Scene.deleted_at.is_(None))
        .order_by(Scene.requirement_id, Scene.sort, Scene.id)
        .all()
    )
    if not scenes:
        return {"requirement": {"id": project_id, "name": "全部用例"}, "scenes": []}

    req_name = {r.id: r.name for r in reqs}
    scene_ids = [s.id for s in scenes]
    checkpoints = (
        db.query(Checkpoint)
        .filter(Checkpoint.scene_id.in_(scene_ids), Checkpoint.deleted_at.is_(None))
        .order_by(Checkpoint.sort, Checkpoint.id)
        .all()
    )
    cp_ids = [cp.id for cp in checkpoints]
    cases = (
        db.query(Case)
        .filter(Case.checkpoint_id.in_(cp_ids), Case.deleted_at.is_(None))
        .order_by(Case.sort, Case.id)
        .all()
        if cp_ids
        else []
    )
    vmap = _bulk_values_map(
        db,
        scene_ids=scene_ids,
        checkpoint_ids=cp_ids,
        case_ids=[c.id for c in cases],
    )
    cps_by_scene: dict[int, list[Checkpoint]] = defaultdict(list)
    for cp in checkpoints:
        cps_by_scene[cp.scene_id].append(cp)
    cases_by_cp: dict[int, list[Case]] = defaultdict(list)
    for c in cases:
        cases_by_cp[c.checkpoint_id].append(c)

    out = []
    for s in scenes:
        cp_out = []
        for cp in cps_by_scene.get(s.id, []):
            cp_out.append(
                {
                    "id": cp.id,
                    "name": cp.name,
                    "sort": cp.sort,
                    "createdAt": iso_dt(getattr(cp, "created_at", None)),
                    "updatedAt": iso_dt(getattr(cp, "updated_at", None)),
                    "values": _v(vmap, "checkpoint", cp.id),
                    "cases": [
                        {
                            "id": c.id,
                            "code": c.code,
                            "name": c.name,
                            "sort": c.sort,
                            "createdAt": iso_dt(getattr(c, "created_at", None)),
                            "updatedAt": iso_dt(getattr(c, "updated_at", None)),
                            "values": _v(vmap, "case", c.id),
                        }
                        for c in cases_by_cp.get(cp.id, [])
                    ],
                }
            )
        out.append(
            {
                "id": s.id,
                "code": s.code,
                "name": s.name,
                "sort": s.sort,
                "requirementId": s.requirement_id,
                "requirementName": req_name.get(s.requirement_id, ""),
                "createdAt": iso_dt(getattr(s, "created_at", None)),
                "updatedAt": iso_dt(getattr(s, "updated_at", None)),
                "values": _v(vmap, "scene", s.id),
                "checkpoints": cp_out,
            }
        )
    return {"requirement": {"id": project_id, "name": "全部用例"}, "scenes": out}
"""Case listing, search, filter, sort, and scene-based pagination queries."""

from fastapi import HTTPException
from sqlalchemy import String, cast, or_
from sqlalchemy.orm import Session

from app.models import Case, Checkpoint, FieldDef, NodeFieldValue, Requirement, Scene
from app.unique import iso_dt


def list_cases_rows(
    db: Session,
    *,
    requirement_id: int | None = None,
    project_id: int | None = None,
    q: str | None = None,
    page: int = 1,
    pageSize: int = 10,
    sortBy: str | None = None,
    sortOrder: str | None = None,
    filterFieldId: int | None = None,
    filterValues: list[str] | None = None,
    include_requirement: bool = False,
):
    query = (
        db.query(Case, Checkpoint, Scene, Requirement)
        .join(Checkpoint, Case.checkpoint_id == Checkpoint.id)
        .join(Scene, Checkpoint.scene_id == Scene.id)
        .join(Requirement, Scene.requirement_id == Requirement.id)
        .filter(
            Case.deleted_at.is_(None),
            Checkpoint.deleted_at.is_(None),
            Scene.deleted_at.is_(None),
            Requirement.deleted_at.is_(None),
        )
    )
    if requirement_id is not None:
        query = query.filter(Scene.requirement_id == requirement_id)
    if project_id is not None:
        query = query.filter(Requirement.project_id == project_id)
    if q:
        like = f"%{q}%"
        module_remark_ids = (
            db.query(NodeFieldValue.entity_id)
            .join(FieldDef, FieldDef.id == NodeFieldValue.field_id)
            .filter(
                NodeFieldValue.entity_type == "case",
                FieldDef.key.in_(("module", "remark")),
                cast(NodeFieldValue.value, String).like(like),
            )
        )
        query = query.filter(
            or_(
                Case.name.like(like),
                Case.code.like(like),
                Checkpoint.name.like(like),
                Scene.name.like(like),
                Scene.code.like(like),
                Case.id.in_(module_remark_ids),
            )
        )
    if filterFieldId is not None:
        fdef = db.get(FieldDef, filterFieldId)
        if not fdef or fdef.type not in ("single", "multi", "single_select", "multi_select"):
            raise HTTPException(400, "filterFieldId must be a single/multi select field")
        vals = [v for v in (filterValues or []) if v is not None and str(v) != ""]
        if not vals:
            raise HTTPException(400, "filterValues required when filterFieldId is set")
        candidates = query.all()
        matched = []
        for case, cp, scene, req in candidates:
            row = (
                db.query(NodeFieldValue)
                .filter(
                    NodeFieldValue.entity_type == "case",
                    NodeFieldValue.entity_id == case.id,
                    NodeFieldValue.field_id == filterFieldId,
                )
                .first()
            )
            raw = row.value if row else None
            if fdef.type in ("multi", "multi_select"):
                arr = raw if isinstance(raw, list) else ([] if raw in (None, "") else [raw])
                ok = any(v in arr for v in vals)
            else:
                ok = raw in vals
            if ok:
                matched.append((case, cp, scene, req))
        rows = matched
    else:
        rows = query.all()

    def sort_key(quad):
        case, _cp, _scene, _req = quad
        if sortBy == "code":
            return case.code or ""
        if sortBy == "updated_at":
            return case.updated_at.isoformat() if case.updated_at else ""
        if sortBy == "created_at":
            return case.created_at.isoformat() if case.created_at else ""
        return (_req.id, _scene.sort, _scene.id, _cp.sort, _cp.id, case.sort, case.id)

    if sortBy in ("code", "updated_at", "created_at"):
        reverse = (sortOrder or "asc").lower() == "desc"
        rows = sorted(rows, key=sort_key, reverse=reverse)
    else:
        rows = sorted(
            rows,
            key=lambda t: (t[3].id, t[2].sort, t[2].id, t[1].sort, t[1].id, t[0].sort, t[0].id),
        )

    has_query = bool(q) or filterFieldId is not None
    has_sort = sortBy in ("code", "updated_at", "created_at")

    if has_query or has_sort:
        scene_ids_ordered: list[int] = []
        seen_sc: set[int] = set()
        for _case, _cp, scene, _req in rows:
            if scene.id not in seen_sc:
                seen_sc.add(scene.id)
                scene_ids_ordered.append(scene.id)
    else:
        sq = (
            db.query(Scene)
            .join(Requirement, Scene.requirement_id == Requirement.id)
            .filter(Scene.deleted_at.is_(None), Requirement.deleted_at.is_(None))
        )
        if requirement_id is not None:
            sq = sq.filter(Scene.requirement_id == requirement_id)
        if project_id is not None:
            sq = sq.filter(Requirement.project_id == project_id)
        scene_ids_ordered = [
            s.id
            for s in sq.order_by(Requirement.id, Scene.sort, Scene.id).all()
        ]

    total_scenes = len(scene_ids_ordered)
    total_cases = len(rows)
    start = (page - 1) * pageSize
    page_scene_ids = scene_ids_ordered[start : start + pageSize]
    page_scene_set = set(page_scene_ids)
    page_rows = [quad for quad in rows if quad[2].id in page_scene_set]

    items = []
    for case, cp, scene, req in page_rows:
        values = [
            {"fieldId": v.field_id, "value": v.value}
            for v in db.query(NodeFieldValue).filter(
                NodeFieldValue.entity_type == "case", NodeFieldValue.entity_id == case.id
            )
        ]
        item = {
            "id": case.id,
            "code": case.code,
            "name": case.name,
            "sceneId": scene.id,
            "sceneCode": scene.code,
            "sceneName": scene.name,
            "checkpointId": cp.id,
            "checkpointName": cp.name,
            "createdAt": iso_dt(getattr(case, "created_at", None)),
            "updatedAt": iso_dt(getattr(case, "updated_at", None)),
            "values": values,
        }
        if include_requirement:
            item["requirementId"] = req.id
            item["requirementName"] = req.name
        items.append(item)
    return {
        "items": items,
        "total": total_scenes,
        "totalScenes": total_scenes,
        "totalCases": total_cases,
        "pageSceneCount": len(page_scene_ids),
        "pageCaseCount": len(items),
        "pageSceneIds": page_scene_ids,
        "page": page,
        "pageSize": pageSize,
        "pageCount": (total_scenes + pageSize - 1) // pageSize,
    }

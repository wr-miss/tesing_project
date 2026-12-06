from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import String, cast, or_
from sqlalchemy.orm import Session

from app.audit import write_audit
from app.db import get_db
from app.deps import actor
from app.models import Case, FieldDef, NodeFieldValue, Checkpoint, Project, Requirement, Scene
from app.routers.nodes import NodeValueIn, put_node_values
from app.schemas import CaseValueIn, NameIn, NamePatch
from app.services.recycle import soft_delete_case, soft_delete_checkpoint, soft_delete_scene
from app.services.snapshots import bump_revision
from app.unique import code_num, ensure_unique, iso_dt, next_case_code, next_scene_code, normalize_case_sort, normalize_requirement_sort, normalize_scene_sort, same_requirement, touch, touch_case

router = APIRouter()


def _get(db, model, id_, name):
    obj = db.get(model, id_)
    if not obj or getattr(obj, "deleted_at", None):
        raise HTTPException(404, f"{name} not found")
    return obj


def _node_values(db: Session, entity_type: str, entity_id: int) -> list[dict]:
    rows = (
        db.query(NodeFieldValue)
        .filter(
            NodeFieldValue.entity_type == entity_type,
            NodeFieldValue.entity_id == entity_id,
        )
        .all()
    )
    return [{"fieldId": v.field_id, "value": v.value} for v in rows]


def _tree(db: Session, requirement_id: int):
    req = _get(db, Requirement, requirement_id, "requirement")
    scenes = db.query(Scene).filter(Scene.requirement_id == requirement_id, Scene.deleted_at.is_(None)).order_by(Scene.sort, Scene.id).all()
    out = []
    for s in scenes:
        cps = db.query(Checkpoint).filter(Checkpoint.scene_id == s.id, Checkpoint.deleted_at.is_(None)).order_by(Checkpoint.sort, Checkpoint.id).all()
        cp_out = []
        for cp in cps:
            cases = db.query(Case).filter(Case.checkpoint_id == cp.id, Case.deleted_at.is_(None)).order_by(Case.sort, Case.id).all()
            cp_out.append(
                {
                    "id": cp.id,
                    "name": cp.name,
                    "sort": cp.sort,
                    "createdAt": iso_dt(getattr(cp, "created_at", None)),
                    "updatedAt": iso_dt(getattr(cp, "updated_at", None)),
                    "values": _node_values(db, "checkpoint", cp.id),
                    "cases": [
                        {
                            "id": c.id,
                            "code": c.code,
                            "name": c.name,
                            "sort": c.sort,
                            "createdAt": iso_dt(getattr(c, "created_at", None)),
                            "updatedAt": iso_dt(getattr(c, "updated_at", None)),
                            "values": _node_values(db, "case", c.id),
                        }
                        for c in cases
                    ],
                }
            )
        out.append(
            {
                "id": s.id,
                "code": s.code,
                "name": s.name,
                "sort": s.sort,
                "createdAt": iso_dt(getattr(s, "created_at", None)),
                "updatedAt": iso_dt(getattr(s, "updated_at", None)),
                "values": _node_values(db, "scene", s.id),
                "checkpoints": cp_out,
            }
        )
    return {"requirement": {"id": req.id, "name": req.name}, "scenes": out}


def _project_tree(db: Session, project_id: int):
    _get(db, Project, project_id, "project")
    reqs = (
        db.query(Requirement)
        .filter(Requirement.project_id == project_id, Requirement.deleted_at.is_(None))
        .order_by(Requirement.id)
        .all()
    )
    out = []
    for req in reqs:
        scenes = (
            db.query(Scene)
            .filter(Scene.requirement_id == req.id, Scene.deleted_at.is_(None))
            .order_by(Scene.sort, Scene.id)
            .all()
        )
        for s in scenes:
            cps = (
                db.query(Checkpoint)
                .filter(Checkpoint.scene_id == s.id, Checkpoint.deleted_at.is_(None))
                .order_by(Checkpoint.sort, Checkpoint.id)
                .all()
            )
            cp_out = []
            for cp in cps:
                cases = (
                    db.query(Case)
                    .filter(Case.checkpoint_id == cp.id, Case.deleted_at.is_(None))
                    .order_by(Case.sort, Case.id)
                    .all()
                )
                cp_out.append(
                    {
                        "id": cp.id,
                        "name": cp.name,
                        "sort": cp.sort,
                        "createdAt": iso_dt(getattr(cp, "created_at", None)),
                        "updatedAt": iso_dt(getattr(cp, "updated_at", None)),
                        "values": _node_values(db, "checkpoint", cp.id),
                        "cases": [
                            {
                                "id": c.id,
                                "code": c.code,
                                "name": c.name,
                                "sort": c.sort,
                                "createdAt": iso_dt(getattr(c, "created_at", None)),
                                "updatedAt": iso_dt(getattr(c, "updated_at", None)),
                                "values": _node_values(db, "case", c.id),
                            }
                            for c in cases
                        ],
                    }
                )
            out.append(
                {
                    "id": s.id,
                    "code": s.code,
                    "name": s.name,
                    "sort": s.sort,
                    "requirementId": req.id,
                    "requirementName": req.name,
                    "createdAt": iso_dt(getattr(s, "created_at", None)),
                    "updatedAt": iso_dt(getattr(s, "updated_at", None)),
                    "values": _node_values(db, "scene", s.id),
                    "checkpoints": cp_out,
                }
            )
    return {"requirement": {"id": project_id, "name": "全部用例"}, "scenes": out}


def _list_cases_rows(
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
            ok = False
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
        rows = sorted(rows, key=lambda t: (t[3].id, t[2].sort, t[2].id, t[1].sort, t[1].id, t[0].sort, t[0].id))

    has_query = bool(q) or filterFieldId is not None
    has_sort = sortBy in ("code", "updated_at", "created_at")

    # 场景分页序列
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

    if has_query or has_sort:
        page_rows = [quad for quad in rows if quad[2].id in page_scene_set]
    else:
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
        # 真正的总页数（向上取整）。之前这里是 len(items)（本页条数），
        # 前端拿它当翻页终止条件会提前断或多翻 —— 名为 pageCount 就得是页数
        "pageCount": (total_scenes + pageSize - 1) // pageSize,
    }


@router.get("/requirements/{id}/tree")
def requirement_tree(id: int, db: Session = Depends(get_db)):
    _get(db, Requirement, id, "requirement")
    normalize_requirement_sort(db, id)
    db.commit()
    return _tree(db, id)


@router.get("/projects/{id}/tree")
def project_tree(id: int, db: Session = Depends(get_db)):
    _get(db, Project, id, "project")
    reqs = (
        db.query(Requirement)
        .filter(Requirement.project_id == id, Requirement.deleted_at.is_(None))
        .order_by(Requirement.id)
        .all()
    )
    for req in reqs:
        normalize_requirement_sort(db, req.id)
    db.commit()
    return _project_tree(db, id)


@router.post("/requirements/{id}/scenes", status_code=201)
def create_scene(id: int, body: NameIn, db: Session = Depends(get_db), who: str = Depends(actor)):
    _get(db, Requirement, id, "requirement")
    ensure_unique(db, Scene, Scene.requirement_id == id, Scene.name == body.name, message="同一需求下场景名称不可重复")
    min_sort = db.query(Scene.sort).filter(Scene.requirement_id == id, Scene.deleted_at.is_(None)).order_by(Scene.sort.asc()).limit(1).scalar()
    obj = Scene(
        requirement_id=id,
        name=body.name,
        code=next_scene_code(db, id),
        sort=(min_sort if min_sort is not None else 0) - 1,
    )
    db.add(obj)
    db.flush()
    normalize_scene_sort(db, id)
    write_audit(db, entity_type="scene", entity_id=obj.id, action="create", actor=who, after={"name": obj.name, "code": obj.code})
    db.commit()
    db.refresh(obj)
    return obj


@router.get("/requirements/{id}/cases")
def list_cases(
    id: int,
    q: str | None = None,
    page: int = Query(1, ge=1),
    pageSize: int = Query(10, ge=1, le=100),
    sortBy: str | None = Query(None),
    sortOrder: str | None = Query(None),
    filterFieldId: int | None = Query(None),
    filterValues: list[str] | None = Query(None),
    db: Session = Depends(get_db),
):
    _get(db, Requirement, id, "requirement")
    return _list_cases_rows(
        db,
        requirement_id=id,
        q=q,
        page=page,
        pageSize=pageSize,
        sortBy=sortBy,
        sortOrder=sortOrder,
        filterFieldId=filterFieldId,
        filterValues=filterValues,
        include_requirement=False,
    )


@router.get("/projects/{id}/cases")
def list_project_cases(
    id: int,
    q: str | None = None,
    page: int = Query(1, ge=1),
    pageSize: int = Query(10, ge=1, le=100),
    sortBy: str | None = Query(None),
    sortOrder: str | None = Query(None),
    filterFieldId: int | None = Query(None),
    filterValues: list[str] | None = Query(None),
    db: Session = Depends(get_db),
):
    _get(db, Project, id, "project")
    return _list_cases_rows(
        db,
        project_id=id,
        q=q,
        page=page,
        pageSize=pageSize,
        sortBy=sortBy,
        sortOrder=sortOrder,
        filterFieldId=filterFieldId,
        filterValues=filterValues,
        include_requirement=True,
    )


@router.patch("/scenes/{id}")
def patch_scene(id: int, body: NamePatch, db: Session = Depends(get_db), who: str = Depends(actor)):
    obj = _get(db, Scene, id, "scene")
    before = {"name": obj.name}
    if body.name is not None:
        ensure_unique(db, Scene, Scene.requirement_id == obj.requirement_id, Scene.name == body.name, message="同一需求下场景名称不可重复", exclude_id=obj.id)
        if obj.name != body.name:
            obj.name = body.name
            # 名字真变了才算「更新」；原地保存不该在时间轴上留下痕迹
            touch(obj)
    write_audit(db, entity_type="scene", entity_id=obj.id, action="update", actor=who, before=before, after={"name": obj.name, "code": obj.code})
    db.commit()
    db.refresh(obj)
    return obj


@router.delete("/scenes/{id}")
def delete_scene(id: int, db: Session = Depends(get_db), who: str = Depends(actor)):
    obj = _get(db, Scene, id, "scene")
    rid = obj.requirement_id
    write_audit(db, entity_type="scene", entity_id=obj.id, action="delete", actor=who, before={"name": obj.name, "code": obj.code})
    soft_delete_scene(db, obj)
    normalize_scene_sort(db, rid)
    normalize_case_sort(db, rid)
    db.commit()
    return {"ok": True, "recycled": True, "parentKept": True, "tree": _tree(db, rid)}


@router.post("/scenes/{id}/checkpoints", status_code=201)
def create_checkpoint(id: int, body: NameIn, db: Session = Depends(get_db), who: str = Depends(actor)):
    _get(db, Scene, id, "scene")
    ensure_unique(db, Checkpoint, Checkpoint.scene_id == id, Checkpoint.name == body.name, message="同一场景下验证点名称不可重复")
    min_sort = db.query(Checkpoint.sort).filter(Checkpoint.scene_id == id, Checkpoint.deleted_at.is_(None)).order_by(Checkpoint.sort.asc()).limit(1).scalar()
    obj = Checkpoint(scene_id=id, name=body.name, sort=(min_sort if min_sort is not None else 0) - 1)
    db.add(obj)
    db.flush()
    # 归一化同场景下验证点 sort
    cps = db.query(Checkpoint).filter(Checkpoint.scene_id == id, Checkpoint.deleted_at.is_(None)).order_by(Checkpoint.sort, Checkpoint.id).all()
    for i, cp in enumerate(cps):
        cp.sort = i
    write_audit(db, entity_type="checkpoint", entity_id=obj.id, action="create", actor=who, after={"name": obj.name})
    db.commit()
    db.refresh(obj)
    return obj


@router.patch("/checkpoints/{id}")
def patch_checkpoint(id: int, db: Session = Depends(get_db), body: NamePatch = None, who: str = Depends(actor)):
    obj = _get(db, Checkpoint, id, "checkpoint")
    before = {"name": obj.name}
    if body and body.name is not None:
        ensure_unique(db, Checkpoint, Checkpoint.scene_id == obj.scene_id, Checkpoint.name == body.name, message="同一场景下验证点名称不可重复", exclude_id=obj.id)
        if obj.name != body.name:
            obj.name = body.name
            touch(obj)
    write_audit(db, entity_type="checkpoint", entity_id=obj.id, action="update", actor=who, before=before, after={"name": obj.name})
    db.commit()
    db.refresh(obj)
    return obj


@router.delete("/checkpoints/{id}")
def delete_checkpoint(id: int, db: Session = Depends(get_db), who: str = Depends(actor)):
    obj = _get(db, Checkpoint, id, "checkpoint")
    rid = same_requirement(db, checkpoint_id=obj.id)
    write_audit(db, entity_type="checkpoint", entity_id=obj.id, action="delete", actor=who, before={"name": obj.name})
    soft_delete_checkpoint(db, obj)
    if rid:
        normalize_requirement_sort(db, rid)
    db.commit()
    return {"ok": True, "recycled": True, "parentKept": True, "tree": _tree(db, rid) if rid else None}


@router.post("/checkpoints/{id}/cases", status_code=201)
def create_case(id: int, body: NameIn, db: Session = Depends(get_db), who: str = Depends(actor)):
    cp = _get(db, Checkpoint, id, "checkpoint")
    ensure_unique(db, Case, Case.checkpoint_id == id, Case.name == body.name, message="同一验证点下用例名称不可重复")
    scene = db.get(Scene, cp.scene_id)
    min_sort = db.query(Case.sort).filter(Case.checkpoint_id == id, Case.deleted_at.is_(None)).order_by(Case.sort.asc()).limit(1).scalar()
    obj = Case(
        checkpoint_id=id,
        name=body.name,
        code=next_case_code(db, scene.requirement_id),
        sort=(min_sort if min_sort is not None else 0) - 1,
    )
    db.add(obj)
    db.flush()
    normalize_case_sort(db, scene.requirement_id)
    write_audit(db, entity_type="case", entity_id=obj.id, action="create", actor=who, after={"name": obj.name, "code": obj.code})
    db.commit()
    db.refresh(obj)
    return obj


@router.patch("/cases/{id}")
def patch_case(id: int, body: NamePatch, db: Session = Depends(get_db), who: str = Depends(actor)):
    obj = _get(db, Case, id, "case")
    before = {"name": obj.name}
    if body.name is not None:
        ensure_unique(db, Case, Case.checkpoint_id == obj.checkpoint_id, Case.name == body.name, message="同一验证点下用例名称不可重复", exclude_id=obj.id)
        if obj.name != body.name:
            obj.name = body.name
            bump_revision(obj)
            # 与 revision 同一判据：名字原地保存不该刷「更新时间」
            touch_case(obj)
    write_audit(db, entity_type="case", entity_id=obj.id, action="update", actor=who, before=before, after={"name": obj.name})
    db.commit()
    db.refresh(obj)
    return obj


@router.delete("/cases/{id}")
def delete_case(id: int, db: Session = Depends(get_db), who: str = Depends(actor)):
    obj = _get(db, Case, id, "case")
    rid = same_requirement(db, case_id=obj.id)
    write_audit(db, entity_type="case", entity_id=obj.id, action="delete", actor=who, before={"name": obj.name})
    soft_delete_case(db, obj)
    if rid:
        normalize_case_sort(db, rid)
    db.commit()
    return {"ok": True, "recycled": True, "parentKept": True, "tree": _tree(db, rid) if rid else None}


@router.get("/cases/{id}/values")
def get_values(id: int, db: Session = Depends(get_db)):
    _get(db, Case, id, "case")
    rows = db.query(NodeFieldValue).filter(NodeFieldValue.entity_type == "case", NodeFieldValue.entity_id == id).all()
    return [{"fieldId": r.field_id, "value": r.value} for r in rows]


@router.put("/cases/{id}/values")
def put_values(id: int, body: list[CaseValueIn], db: Session = Depends(get_db), who: str = Depends(actor)):
    """用例字段值（旧路径）。

    与 `PUT /nodes/case/{id}/values` 是同一件事，这里**直接委托**过去。
    原先两处各写了一份「值有没有真的变」的判据，结果分家：一个入口按判据刷
    更新时间，另一个无条件刷 —— 同一操作走不同路径，行为就不一样。
    判据只留一份，才不会再漂移。
    """
    _get(db, Case, id, "case")
    payload = [NodeValueIn(fieldId=i.fieldId, value=i.value) for i in body]
    return put_node_values("case", id, payload, db, who)


SELECT_FIELD_TYPES = ("single", "multi", "single_select", "multi_select")


def _normalize_select_value(field_type: str, value):
    """单选取标量、多选取数组；空串 / 空数组 / null 视为清空（返回 None）。"""
    if field_type in ("multi", "multi_select"):
        if value in (None, "", []):
            return None
        parts = value if isinstance(value, list) else [value]
        out = [str(v) for v in parts if v is not None and str(v) != ""]
        return out or None
    if isinstance(value, list):
        value = value[0] if value else None
    if value is None:
        return None
    text = str(value)
    return text if text != "" else None


@router.put("/cases/batch-values")
def batch_values(body: dict, db: Session = Depends(get_db), who: str = Depends(actor)):
    """把选中的用例统一更新为某个单/多选字段的选项值；value 为 null 表示清空该字段。"""
    field_id = body.get("fieldId") or body.get("field_id")
    if not field_id:
        raise HTTPException(400, "fieldId 必填")
    field = db.get(FieldDef, field_id)
    if not field:
        raise HTTPException(404, "field not found")
    if field.type not in SELECT_FIELD_TYPES:
        raise HTTPException(400, "仅支持单选 / 多选字段批量修改")

    case_ids: list[int] = []
    for raw in body.get("caseIds") or body.get("case_ids") or []:
        try:
            cid = int(raw)
        except (TypeError, ValueError):
            continue
        if cid not in case_ids:
            case_ids.append(cid)

    value = _normalize_select_value(field.type, body.get("value"))
    updated = 0
    skipped = 0
    for case_id in case_ids:
        case = db.get(Case, case_id)
        if not case or case.deleted_at:
            skipped += 1
            continue
        row = (
            db.query(NodeFieldValue)
            .filter(
                NodeFieldValue.entity_type == "case",
                NodeFieldValue.entity_id == case_id,
                NodeFieldValue.field_id == field_id,
            )
            .first()
        )
        if row:
            before_value = row.value
            row.value = value
        else:
            before_value = None
            db.add(
                NodeFieldValue(
                    entity_type="case",
                    entity_id=case_id,
                    field_id=field_id,
                    value=value,
                )
            )
        # 批量改选中用例时，已经等于目标值的那些不该被算作「更新」——
        # 否则一次批量操作会把整批用例的更新时间全刷成同一秒，看着像都改过。
        if before_value != value:
            touch_case(case)
            bump_revision(case)
        write_audit(
            db,
            entity_type="case",
            entity_id=case_id,
            action="update_values",
            actor=who,
            before={field_id: before_value},
            after={field_id: value},
        )
        updated += 1
    db.commit()
    return {"ok": True, "updated": updated, "skipped": skipped}


@router.post("/cases/{id}/duplicate", status_code=201)
def duplicate_case(id: int, db: Session = Depends(get_db), who: str = Depends(actor)):
    src = _get(db, Case, id, "case")
    name = f"{src.name} (副本)"
    n = 2
    while db.query(Case).filter(Case.checkpoint_id == src.checkpoint_id, Case.name == name, Case.deleted_at.is_(None)).first():
        name = f"{src.name} (副本{n})"
        n += 1
    cp = db.get(Checkpoint, src.checkpoint_id)
    scene = db.get(Scene, cp.scene_id)
    copy = Case(checkpoint_id=src.checkpoint_id, name=name, code=next_case_code(db, scene.requirement_id), sort=src.sort + 1)
    db.add(copy)
    db.flush()
    for v in db.query(NodeFieldValue).filter(NodeFieldValue.entity_type == "case", NodeFieldValue.entity_id == src.id):
        db.add(NodeFieldValue(entity_type="case", entity_id=copy.id, field_id=v.field_id, value=v.value))
    write_audit(db, entity_type="case", entity_id=copy.id, action="duplicate", actor=who, after={"from": src.id})
    db.commit()
    db.refresh(copy)
    return copy


@router.post("/cases/batch-delete")
def batch_delete_cases(body: dict, db: Session = Depends(get_db), who: str = Depends(actor)):
    ids = body.get("caseIds") or body.get("case_ids") or []
    req_ids = set()
    deleted = 0
    for cid in ids:
        obj = db.get(Case, cid)
        if not obj:
            continue
        rid = same_requirement(db, case_id=cid)
        if rid:
            req_ids.add(rid)
        write_audit(db, entity_type="case", entity_id=cid, action="delete", actor=who, before={"name": obj.name, "code": obj.code})
        soft_delete_case(db, obj)
        deleted += 1
    db.flush()
    for rid in req_ids:
        normalize_case_sort(db, rid)
    db.commit()
    trees = {str(rid): _tree(db, rid) for rid in req_ids}
    return {"ok": True, "deleted": deleted, "trees": trees}


@router.post("/scenes/{id}/duplicate", status_code=201)
def duplicate_scene(id: int, db: Session = Depends(get_db), who: str = Depends(actor)):
    src = _get(db, Scene, id, "scene")
    name = f"{src.name} (副本)"
    n = 2
    while db.query(Scene).filter(Scene.requirement_id == src.requirement_id, Scene.name == name, Scene.deleted_at.is_(None)).first():
        name = f"{src.name} (副本{n})"
        n += 1
    # 复制结果放最顶部（与新建场景一致）
    min_sort = (
        db.query(Scene.sort)
        .filter(Scene.requirement_id == src.requirement_id, Scene.deleted_at.is_(None))
        .order_by(Scene.sort.asc())
        .limit(1)
        .scalar()
    )
    copy = Scene(
        requirement_id=src.requirement_id,
        name=name,
        code=next_scene_code(db, src.requirement_id),
        sort=(min_sort if min_sort is not None else 0) - 1,
    )
    db.add(copy)
    db.flush()
    for cp in db.query(Checkpoint).filter(Checkpoint.scene_id == src.id, Checkpoint.deleted_at.is_(None)).order_by(Checkpoint.sort, Checkpoint.id):
        ncp = Checkpoint(scene_id=copy.id, name=cp.name, sort=cp.sort)
        db.add(ncp)
        db.flush()
        for case in db.query(Case).filter(Case.checkpoint_id == cp.id, Case.deleted_at.is_(None)).order_by(Case.sort, Case.id):
            nc = Case(checkpoint_id=ncp.id, name=case.name, code=next_case_code(db, src.requirement_id), sort=case.sort)
            db.add(nc)
            db.flush()
            for v in db.query(NodeFieldValue).filter(NodeFieldValue.entity_type == "case", NodeFieldValue.entity_id == case.id):
                db.add(NodeFieldValue(entity_type="case", entity_id=nc.id, field_id=v.field_id, value=v.value))
    normalize_requirement_sort(db, src.requirement_id)
    write_audit(db, entity_type="scene", entity_id=copy.id, action="duplicate", actor=who, after={"from": src.id})
    db.commit()
    db.refresh(copy)
    return copy


@router.post("/checkpoints/{id}/duplicate", status_code=201)
def duplicate_checkpoint(id: int, db: Session = Depends(get_db), who: str = Depends(actor)):
    src = _get(db, Checkpoint, id, "checkpoint")
    scene = db.get(Scene, src.scene_id)
    name = f"{src.name} (副本)"
    n = 2
    while db.query(Checkpoint).filter(Checkpoint.scene_id == src.scene_id, Checkpoint.name == name, Checkpoint.deleted_at.is_(None)).first():
        name = f"{src.name} (副本{n})"
        n += 1
    copy = Checkpoint(scene_id=src.scene_id, name=name, sort=src.sort + 1)
    db.add(copy)
    db.flush()
    for case in db.query(Case).filter(Case.checkpoint_id == src.id, Case.deleted_at.is_(None)).order_by(Case.sort, Case.id):
        nc = Case(checkpoint_id=copy.id, name=case.name, code=next_case_code(db, scene.requirement_id), sort=case.sort)
        db.add(nc)
        db.flush()
        for v in db.query(NodeFieldValue).filter(NodeFieldValue.entity_type == "case", NodeFieldValue.entity_id == case.id):
            db.add(NodeFieldValue(entity_type="case", entity_id=nc.id, field_id=v.field_id, value=v.value))
    if scene:
        normalize_case_sort(db, scene.requirement_id)
    write_audit(db, entity_type="checkpoint", entity_id=copy.id, action="duplicate", actor=who, after={"from": src.id})
    db.commit()
    db.refresh(copy)
    return copy


@router.put("/requirements/{id}/scenes/order")
def order_scenes(id: int, body: list[dict], db: Session = Depends(get_db), who: str = Depends(actor)):
    _get(db, Requirement, id, "requirement")
    for i, item in enumerate(body):
        obj = db.get(Scene, item.get("id"))
        if obj and obj.requirement_id == id and obj.deleted_at is None:
            obj.sort = item.get("sort", i)
    normalize_scene_sort(db, id)
    normalize_case_sort(db, id)
    write_audit(db, entity_type="requirement", entity_id=id, action="reorder_scenes", actor=who)
    db.commit()
    return _tree(db, id)


@router.put("/scenes/{id}/checkpoints/order")
def order_checkpoints(id: int, body: list[dict], db: Session = Depends(get_db), who: str = Depends(actor)):
    scene = _get(db, Scene, id, "scene")
    for i, item in enumerate(body):
        obj = db.get(Checkpoint, item.get("id"))
        target_scene = item.get("sceneId") or item.get("scene_id") or id
        if not obj:
            continue
        if same_requirement(db, scene_id=target_scene) != scene.requirement_id:
            raise HTTPException(400, "只能在同一需求内拖拽")
        obj.scene_id = target_scene
        obj.sort = item.get("sort", i)
    write_audit(db, entity_type="scene", entity_id=id, action="reorder_checkpoints", actor=who)
    db.commit()
    return _tree(db, scene.requirement_id)


@router.put("/checkpoints/{id}/cases/order")
def order_cases(id: int, body: list[dict], db: Session = Depends(get_db), who: str = Depends(actor)):
    cp = _get(db, Checkpoint, id, "checkpoint")
    rid = same_requirement(db, checkpoint_id=id)
    for i, item in enumerate(body):
        obj = db.get(Case, item.get("id"))
        target_cp = item.get("checkpointId") or item.get("checkpoint_id") or id
        if not obj:
            continue
        if same_requirement(db, checkpoint_id=target_cp) != rid:
            raise HTTPException(400, "只能在同一需求内拖拽")
        obj.checkpoint_id = target_cp
        obj.sort = item.get("sort", i)
    if rid:
        normalize_case_sort(db, rid)
    write_audit(db, entity_type="checkpoint", entity_id=id, action="reorder_cases", actor=who)
    db.commit()
    return _tree(db, rid)


@router.post("/requirements/{id}/cases/renumber")
def renumber(id: int, db: Session = Depends(get_db), who: str = Depends(actor)):
    """**只重排位置（sort），不再改写编号。**

    这个端点从前会把该需求下所有用例的 code 按树序重写一遍 —— `TC-001`
    于是变成「当前树里的第 1 条」，一个位置冒充了身份。现在编号是永久编号，
    「重排编号」这件事本身已不存在，端点保留只为把散落的 sort 归一化。

    路径名保持不变：改名会让旧调用方 404，而它现在的语义已经无害。
    """
    _get(db, Requirement, id, "requirement")
    counts = normalize_requirement_sort(db, id)
    write_audit(
        db,
        entity_type="requirement",
        entity_id=id,
        action="normalize_sort",
        actor=who,
        after=counts,
    )
    db.commit()
    return {"ok": True, "count": counts["cases"], **counts, "codesChanged": False}


@router.post("/tree/batch-recycle")
def batch_recycle(body: dict, db: Session = Depends(get_db), who: str = Depends(actor)):
    """Recycle exactly the listed nodes. Never infers/deletes a parent that was not listed."""
    scene_ids = {int(x) for x in (body.get("sceneIds") or body.get("scene_ids") or [])}
    cp_ids = {int(x) for x in (body.get("checkpointIds") or body.get("checkpoint_ids") or [])}
    case_ids = {int(x) for x in (body.get("caseIds") or body.get("case_ids") or [])}
    rids: set[int] = set()
    for sid in scene_ids:
        obj = db.get(Scene, sid)
        if not obj or obj.deleted_at:
            continue
        rids.add(obj.requirement_id)
        write_audit(db, entity_type="scene", entity_id=sid, action="delete", actor=who, before={"name": obj.name})
        soft_delete_scene(db, obj)
    for cid in cp_ids:
        obj = db.get(Checkpoint, cid)
        if not obj or obj.deleted_at:
            continue
        if obj.scene_id in scene_ids:
            continue
        rid = same_requirement(db, checkpoint_id=cid)
        if rid:
            rids.add(rid)
        write_audit(db, entity_type="checkpoint", entity_id=cid, action="delete", actor=who, before={"name": obj.name})
        soft_delete_checkpoint(db, obj)
    for kid in case_ids:
        obj = db.get(Case, kid)
        if not obj or obj.deleted_at:
            continue
        cp = db.get(Checkpoint, obj.checkpoint_id)
        if cp and (cp.id in cp_ids or cp.scene_id in scene_ids):
            continue
        rid = same_requirement(db, case_id=kid)
        if rid:
            rids.add(rid)
        write_audit(db, entity_type="case", entity_id=kid, action="delete", actor=who, before={"name": obj.name})
        soft_delete_case(db, obj)
    for rid in rids:
        normalize_requirement_sort(db, rid)
    db.commit()
    return {
        "ok": True,
        "parentKept": True,
        "requirementIds": sorted(rids),
        "trees": {str(rid): _tree(db, rid) for rid in rids},
    }


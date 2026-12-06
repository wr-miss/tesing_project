from datetime import datetime

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import (
    Attachment,
    Case,
    Checkpoint,
    NodeFieldValue,
    Project,
    Requirement,
    Scene,
    utc_iso,
    utcnow,
)
from app.unique import normalize_requirement_sort


def _iso(dt: datetime | None):
    return utc_iso(dt)


def mark(obj, when: datetime):
    if obj and obj.deleted_at is None:
        obj.deleted_at = when


def soft_delete_case(db: Session, case: Case, when: datetime | None = None):
    when = when or utcnow()
    mark(case, when)
    return case.checkpoint_id


def soft_delete_checkpoint(db: Session, cp: Checkpoint, when: datetime | None = None):
    when = when or utcnow()
    mark(cp, when)
    for case in db.query(Case).filter(Case.checkpoint_id == cp.id, Case.deleted_at.is_(None)):
        mark(case, when)


def soft_delete_scene(db: Session, scene: Scene, when: datetime | None = None):
    when = when or utcnow()
    mark(scene, when)
    for cp in db.query(Checkpoint).filter(Checkpoint.scene_id == scene.id, Checkpoint.deleted_at.is_(None)):
        soft_delete_checkpoint(db, cp, when)


def soft_delete_requirement(db: Session, req: Requirement, when: datetime | None = None):
    when = when or utcnow()
    mark(req, when)
    for scene in db.query(Scene).filter(Scene.requirement_id == req.id, Scene.deleted_at.is_(None)):
        soft_delete_scene(db, scene, when)


def soft_delete_project(db: Session, project: Project, when: datetime | None = None):
    when = when or utcnow()
    mark(project, when)
    for req in db.query(Requirement).filter(Requirement.project_id == project.id, Requirement.deleted_at.is_(None)):
        soft_delete_requirement(db, req, when)


def _restore_ancestors_for_case(db: Session, case: Case):
    cp = db.get(Checkpoint, case.checkpoint_id)
    if not cp:
        return None
    scene = db.get(Scene, cp.scene_id)
    if not scene:
        return None
    req = db.get(Requirement, scene.requirement_id)
    project = db.get(Project, req.project_id) if req else None
    if project:
        project.deleted_at = None
    if req:
        req.deleted_at = None
    scene.deleted_at = None
    cp.deleted_at = None
    return scene.requirement_id


def restore_case(db: Session, case: Case) -> int | None:
    case.deleted_at = None
    return _restore_ancestors_for_case(db, case)


def restore_checkpoint(db: Session, cp: Checkpoint) -> int | None:
    cp.deleted_at = None
    for case in db.query(Case).filter(Case.checkpoint_id == cp.id):
        case.deleted_at = None
    scene = db.get(Scene, cp.scene_id)
    if not scene:
        return None
    req = db.get(Requirement, scene.requirement_id)
    project = db.get(Project, req.project_id) if req else None
    if project:
        project.deleted_at = None
    if req:
        req.deleted_at = None
    scene.deleted_at = None
    return scene.requirement_id


def restore_scene(db: Session, scene: Scene) -> int | None:
    scene.deleted_at = None
    for cp in db.query(Checkpoint).filter(Checkpoint.scene_id == scene.id):
        cp.deleted_at = None
        for case in db.query(Case).filter(Case.checkpoint_id == cp.id):
            case.deleted_at = None
    req = db.get(Requirement, scene.requirement_id)
    project = db.get(Project, req.project_id) if req else None
    if project:
        project.deleted_at = None
    if req:
        req.deleted_at = None
    return scene.requirement_id


def restore_requirement(db: Session, req: Requirement) -> list[int]:
    req.deleted_at = None
    project = db.get(Project, req.project_id)
    if project:
        project.deleted_at = None
    for scene in db.query(Scene).filter(Scene.requirement_id == req.id):
        scene.deleted_at = None
        for cp in db.query(Checkpoint).filter(Checkpoint.scene_id == scene.id):
            cp.deleted_at = None
            for case in db.query(Case).filter(Case.checkpoint_id == cp.id):
                case.deleted_at = None
    return [req.id]


def restore_project(db: Session, project: Project) -> list[int]:
    project.deleted_at = None
    rids = []
    for req in db.query(Requirement).filter(Requirement.project_id == project.id):
        req.deleted_at = None
        rids.append(req.id)
        for scene in db.query(Scene).filter(Scene.requirement_id == req.id):
            scene.deleted_at = None
            for cp in db.query(Checkpoint).filter(Checkpoint.scene_id == scene.id):
                cp.deleted_at = None
                for case in db.query(Case).filter(Case.checkpoint_id == cp.id):
                    case.deleted_at = None
    return rids


def _purge_runs(db: Session, *, project_id: int | None = None, requirement_id: int | None = None) -> int:
    """硬删除项目 / 需求之前，先清掉挂在它们下面的批次与台账。

    `test_runs` 有指向 projects / requirements 的外键，而连接层开了
    `PRAGMA foreign_keys=ON` —— 不清就会直接抛外键约束错误。
    批次被删时，它的台账明细（ExecutionResult）由 cascade 一并删除。
    """
    from app.models import TestRun

    q = db.query(TestRun)
    if project_id is not None:
        q = q.filter(TestRun.project_id == project_id)
    if requirement_id is not None:
        q = q.filter(TestRun.requirement_id == requirement_id)
    n = 0
    for run in q.all():
        db.delete(run)
        n += 1
    return n


def _drop_node_data(db: Session, entity_type: str, ids: list[int]) -> None:
    """清掉若干实体自身的字段值与附件。

    这两张表刻意**没有** ORM 关系（字段值保持纯文本、附件独立于字段值），
    所以删实体时不会自动级联 —— 不清就会留下孤儿行。

    孤儿的危害不只是垃圾数据：SQLite 的主键是 `max(rowid)+1`，**删掉最大那条后
    新行会复用它的 id**。于是新用例拿到旧 id，就会撞上旧孤儿行 ——
    轻则直接抛唯一约束错误（`node_field_values` 有唯一约束，所以还算走运），
    重则在不带约束的路径上**静默读到上一条用例的值**。
    """
    if not ids:
        return
    db.query(NodeFieldValue).filter(
        NodeFieldValue.entity_type == entity_type, NodeFieldValue.entity_id.in_(ids)
    ).delete(synchronize_session=False)
    db.query(Attachment).filter(
        Attachment.entity_type == entity_type, Attachment.entity_id.in_(ids)
    ).delete(synchronize_session=False)


def _ids(db: Session, model, *filters) -> list[int]:
    return [r[0] for r in db.query(model.id).filter(*filters)]


def purge_case(db: Session, case: Case):
    _drop_node_data(db, "case", [case.id])
    db.delete(case)


def purge_checkpoint(db: Session, cp: Checkpoint):
    case_ids = _ids(db, Case, Case.checkpoint_id == cp.id)
    _drop_node_data(db, "case", case_ids)
    _drop_node_data(db, "checkpoint", [cp.id])
    db.delete(cp)


def purge_scene(db: Session, scene: Scene):
    cp_ids = _ids(db, Checkpoint, Checkpoint.scene_id == scene.id)
    case_ids = _ids(db, Case, Case.checkpoint_id.in_(cp_ids)) if cp_ids else []
    _drop_node_data(db, "case", case_ids)
    _drop_node_data(db, "checkpoint", cp_ids)
    _drop_node_data(db, "scene", [scene.id])
    db.delete(scene)


def purge_requirement(db: Session, req: Requirement):
    scene_ids = _ids(db, Scene, Scene.requirement_id == req.id)
    cp_ids = _ids(db, Checkpoint, Checkpoint.scene_id.in_(scene_ids)) if scene_ids else []
    case_ids = _ids(db, Case, Case.checkpoint_id.in_(cp_ids)) if cp_ids else []
    _drop_node_data(db, "case", case_ids)
    _drop_node_data(db, "checkpoint", cp_ids)
    _drop_node_data(db, "scene", scene_ids)
    _purge_runs(db, requirement_id=req.id)
    db.delete(req)


def purge_project(db: Session, project: Project):
    req_ids = _ids(db, Requirement, Requirement.project_id == project.id)
    for rid in req_ids:
        req = db.get(Requirement, rid)
        if req is not None:
            purge_requirement(db, req)
    _purge_runs(db, project_id=project.id)
    db.delete(project)


def _project_of_scene(db: Session, scene: Scene):
    req = db.get(Requirement, scene.requirement_id)
    return db.get(Project, req.project_id) if req else None


def list_recycle(db: Session, entity_type: str | None, page: int, page_size: int):
    items = []

    if not entity_type or entity_type == "project":
        for p in db.query(Project).filter(Project.deleted_at.isnot(None)).order_by(Project.deleted_at.desc(), Project.id.desc()):
            items.append({
                "entityType": "project",
                "id": p.id,
                "name": p.name,
                "code": None,
                "deletedAt": _iso(p.deleted_at),
                "projectId": p.id,
                "projectName": p.name,
            })

    if not entity_type or entity_type == "requirement":
        for req in db.query(Requirement).filter(Requirement.deleted_at.isnot(None)).order_by(Requirement.deleted_at.desc(), Requirement.id.desc()):
            project = db.get(Project, req.project_id)
            items.append({
                "entityType": "requirement",
                "id": req.id,
                "name": req.name,
                "code": None,
                "deletedAt": _iso(req.deleted_at),
                "projectId": project.id if project else None,
                "projectName": project.name if project else None,
                "requirementId": req.id,
                "requirementName": req.name,
                "cascaded": bool(project and project.deleted_at),
            })

    if not entity_type or entity_type == "scene":
        for s in db.query(Scene).filter(Scene.deleted_at.isnot(None)).order_by(Scene.deleted_at.desc(), Scene.id.desc()):
            req = db.get(Requirement, s.requirement_id)
            project = db.get(Project, req.project_id) if req else None
            items.append({
                "entityType": "scene",
                "id": s.id,
                "name": s.name,
                "code": s.code,
                "deletedAt": _iso(s.deleted_at),
                "projectId": project.id if project else None,
                "projectName": project.name if project else None,
                "requirementId": s.requirement_id,
                "requirementName": req.name if req else None,
                "cascaded": bool(project and project.deleted_at),
            })

    if not entity_type or entity_type == "checkpoint":
        for cp in db.query(Checkpoint).filter(Checkpoint.deleted_at.isnot(None)).order_by(Checkpoint.deleted_at.desc(), Checkpoint.id.desc()):
            scene = db.get(Scene, cp.scene_id)
            req = db.get(Requirement, scene.requirement_id) if scene else None
            project = db.get(Project, req.project_id) if req else None
            items.append({
                "entityType": "checkpoint",
                "id": cp.id,
                "name": cp.name,
                "code": None,
                "deletedAt": _iso(cp.deleted_at),
                "projectId": project.id if project else None,
                "projectName": project.name if project else None,
                "requirementId": req.id if req else None,
                "requirementName": req.name if req else None,
                "sceneId": scene.id if scene else None,
                "sceneName": scene.name if scene else None,
                "sceneCode": scene.code if scene else None,
                "cascaded": bool((scene and scene.deleted_at) or (project and project.deleted_at)),
            })

    if not entity_type or entity_type == "case":
        for case in db.query(Case).filter(Case.deleted_at.isnot(None)).order_by(Case.deleted_at.desc(), Case.id.desc()):
            cp = db.get(Checkpoint, case.checkpoint_id)
            scene = db.get(Scene, cp.scene_id) if cp else None
            req = db.get(Requirement, scene.requirement_id) if scene else None
            project = db.get(Project, req.project_id) if req else None
            items.append({
                "entityType": "case",
                "id": case.id,
                "name": case.name,
                "code": case.code,
                "deletedAt": _iso(case.deleted_at),
                "projectId": project.id if project else None,
                "projectName": project.name if project else None,
                "requirementId": req.id if req else None,
                "requirementName": req.name if req else None,
                "sceneId": scene.id if scene else None,
                "sceneName": scene.name if scene else None,
                "sceneCode": scene.code if scene else None,
                "checkpointId": cp.id if cp else None,
                "checkpointName": cp.name if cp else None,
                "cascaded": bool((cp and cp.deleted_at) or (scene and scene.deleted_at) or (project and project.deleted_at)),
            })

    items.sort(key=lambda x: (x.get("deletedAt") or "", x["entityType"], x["id"]), reverse=True)
    total = len(items)
    page_items = items[(page - 1) * page_size: (page - 1) * page_size + page_size]
    return {"items": page_items, "total": total, "page": page, "pageSize": page_size}


def get_deleted(db: Session, entity_type: str, id_: int):
    model = {"project": Project, "requirement": Requirement, "scene": Scene, "checkpoint": Checkpoint, "case": Case}.get(entity_type)
    if not model:
        raise HTTPException(400, "entityType 须为 project/requirement/scene/checkpoint/case")
    obj = db.get(model, id_)
    if not obj or obj.deleted_at is None:
        raise HTTPException(404, f"{entity_type} not in recycle")
    return obj


def restore_one(db: Session, entity_type: str, id_: int) -> list[int]:
    obj = get_deleted(db, entity_type, id_)
    rids: list[int] = []
    if entity_type == "project":
        rids = restore_project(db, obj)
    elif entity_type == "requirement":
        rids = restore_requirement(db, obj)
    elif entity_type == "scene":
        rid = restore_scene(db, obj)
        if rid:
            rids = [rid]
    elif entity_type == "checkpoint":
        rid = restore_checkpoint(db, obj)
        if rid:
            rids = [rid]
    else:
        rid = restore_case(db, obj)
        if rid:
            rids = [rid]
    for rid in rids:
        normalize_requirement_sort(db, rid)
    return rids


def _live_requirement_ids(db: Session, entity_type: str, obj) -> list[int]:
    from app.unique import same_requirement

    if entity_type == "scene":
        return [obj.requirement_id]
    if entity_type == "checkpoint":
        rid = same_requirement(db, checkpoint_id=obj.id)
        return [rid] if rid else []
    if entity_type == "case":
        rid = same_requirement(db, case_id=obj.id)
        return [rid] if rid else []
    return []


def purge_one(db: Session, entity_type: str, id_: int) -> list[int]:
    obj = get_deleted(db, entity_type, id_)
    rids = _live_requirement_ids(db, entity_type, obj)
    if entity_type == "project":
        purge_project(db, obj)
        rids = []
    elif entity_type == "requirement":
        purge_requirement(db, obj)
        rids = []
    elif entity_type == "scene":
        purge_scene(db, obj)
    elif entity_type == "checkpoint":
        purge_checkpoint(db, obj)
    else:
        purge_case(db, obj)
    db.flush()
    kept = []
    for rid in rids:
        req = db.get(Requirement, rid)
        if req and req.deleted_at is None:
            normalize_requirement_sort(db, rid)
            kept.append(rid)
    return kept

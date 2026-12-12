from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.audit import write_audit
from app.db import get_db
from app.deps import actor, require_user
from app.models import Case, Checkpoint, Project, Requirement, RequirementGroup, Scene, User
from app.services.access import require_role
from app.schemas import GroupCreate, GroupPatch

router = APIRouter()


def _get(db: Session, model, id_, name):
    obj = db.get(model, id_)
    if not obj or getattr(obj, "deleted_at", None):
        raise HTTPException(404, f"{name} not found")
    return obj


def _case_count_for_requirement(db: Session, requirement_id: int) -> int:
    return (
        db.query(func.count(Case.id))
        .join(Checkpoint, Case.checkpoint_id == Checkpoint.id)
        .join(Scene, Checkpoint.scene_id == Scene.id)
        .filter(
            Scene.requirement_id == requirement_id,
            Case.deleted_at.is_(None),
            Checkpoint.deleted_at.is_(None),
            Scene.deleted_at.is_(None),
        )
        .scalar()
        or 0
    )


def _nav_requirement(db: Session, req: Requirement) -> dict:
    return {
        "id": req.id,
        "name": req.name,
        "caseCount": _case_count_for_requirement(db, req.id),
        "groupId": req.group_id,
    }


def _group_ancestors(db: Session, group: RequirementGroup) -> list[int]:
    """自下而上的祖先 id 链（不含自己）。断环兜底：链上出现自己或超长即停。"""
    chain: list[int] = []
    seen = {group.id}
    cur = group
    while cur.parent_id is not None:
        if cur.parent_id in seen or len(chain) > 64:
            break  # 理论上不会发生（写入侧有环校验），防御性兜底
        parent = db.get(RequirementGroup, cur.parent_id)
        if parent is None:
            break
        chain.append(parent.id)
        seen.add(parent.id)
        cur = parent
    return chain


def _check_parent(db: Session, project_id: int, parent_id: int | None, self_id: int | None) -> None:
    """父组合法性：存在、同项目、不能是自己或自己的后代（成环）。"""
    if parent_id is None:
        return
    parent = db.get(RequirementGroup, parent_id)
    if not parent or parent.project_id != project_id:
        raise HTTPException(400, "上级分组不存在或不属于当前项目")
    if self_id is not None:
        if parent.id == self_id:
            raise HTTPException(400, "不能把分组挂到自己下面")
        # 沿 parent 链向上走，遇到自己 = 目标父组是自己的后代
        seen = {self_id}
        cur = parent
        while cur.parent_id is not None:
            if cur.parent_id in seen:
                raise HTTPException(400, "不能把分组挂到自己的子分组下面（会成环）")
            nxt = db.get(RequirementGroup, cur.parent_id)
            if nxt is None:
                break
            seen.add(cur.id)
            cur = nxt


@router.get("/projects/{id}/nav")
def project_nav(id: int, db: Session = Depends(get_db), user: User = Depends(require_user)):
    _get(db, Project, id, "project")
    require_role(db, user, id, "view")
    reqs = (
        db.query(Requirement)
        .filter(Requirement.project_id == id, Requirement.deleted_at.is_(None))
        .order_by(Requirement.id)
        .all()
    )
    groups = (
        db.query(RequirementGroup)
        .filter(RequirementGroup.project_id == id)
        .order_by(RequirementGroup.sort, RequirementGroup.id)
        .all()
    )
    total = 0
    by_group: dict[int | None, list[dict]] = {None: []}
    for g in groups:
        by_group[g.id] = []
    for req in reqs:
        item = _nav_requirement(db, req)
        total += item["caseCount"]
        key = req.group_id if req.group_id in by_group else None
        by_group[key].append(item)
    return {
        "totalCaseCount": total,
        # 扁平返回 + parentId，前端自行组树；嵌套后每个分组的直接需求仍挂在 requirements 下
        "groups": [
            {
                "id": g.id,
                "name": g.name,
                "sort": g.sort,
                "parentId": g.parent_id,
                "requirements": by_group.get(g.id, []),
            }
            for g in groups
        ],
        "ungrouped": by_group.get(None, []),
    }


@router.post("/projects/{id}/groups", status_code=201)
def create_group(
    id: int, body: GroupCreate, db: Session = Depends(get_db), who: str = Depends(actor), user: User = Depends(require_user)
):
    _get(db, Project, id, "project")
    require_role(db, user, id, "edit")
    _check_parent(db, id, body.parentId, None)
    max_sort = (
        db.query(func.max(RequirementGroup.sort))
        .filter(RequirementGroup.project_id == id, RequirementGroup.parent_id == body.parentId)
        .scalar()
    )
    obj = RequirementGroup(
        project_id=id,
        parent_id=body.parentId,
        name=body.name,
        sort=(max_sort if max_sort is not None else -1) + 1,
    )
    db.add(obj)
    db.flush()
    write_audit(
        db, entity_type="requirement_group", entity_id=obj.id, action="create", actor=who,
        after={"name": obj.name, "parentId": obj.parent_id},
    )
    db.commit()
    db.refresh(obj)
    return {"id": obj.id, "projectId": obj.project_id, "name": obj.name, "sort": obj.sort, "parentId": obj.parent_id}


@router.patch("/groups/{id}")
def patch_group(
    id: int, body: GroupPatch, db: Session = Depends(get_db), who: str = Depends(actor), user: User = Depends(require_user)
):
    obj = db.get(RequirementGroup, id)
    if not obj:
        raise HTTPException(404, "group not found")
    require_role(db, user, obj.project_id, "edit")
    before = {"name": obj.name, "sort": obj.sort, "parentId": obj.parent_id}
    if body.name is not None:
        obj.name = body.name
    if body.sort is not None:
        obj.sort = body.sort
    data = body.model_dump(exclude_unset=True)
    if "parentId" in data:
        _check_parent(db, obj.project_id, data["parentId"], obj.id)
        obj.parent_id = data["parentId"]
    write_audit(
        db,
        entity_type="requirement_group",
        entity_id=obj.id,
        action="update",
        actor=who,
        before=before,
        after={"name": obj.name, "sort": obj.sort, "parentId": obj.parent_id},
    )
    db.commit()
    db.refresh(obj)
    return {"id": obj.id, "projectId": obj.project_id, "name": obj.name, "sort": obj.sort, "parentId": obj.parent_id}


@router.delete("/groups/{id}")
def delete_group(
    id: int, db: Session = Depends(get_db), who: str = Depends(actor), user: User = Depends(require_user)
):
    obj = db.get(RequirementGroup, id)
    if not obj:
        raise HTTPException(404, "group not found")
    require_role(db, user, obj.project_id, "edit")
    write_audit(
        db,
        entity_type="requirement_group",
        entity_id=obj.id,
        action="delete",
        actor=who,
        before={"name": obj.name},
    )
    # 组内需求回到「未分组」；子分组整体上移一级（树的形状保留，不跟着删）
    db.query(Requirement).filter(Requirement.group_id == id).update({Requirement.group_id: None})
    db.query(RequirementGroup).filter(RequirementGroup.parent_id == id).update(
        {RequirementGroup.parent_id: obj.parent_id}
    )
    db.delete(obj)
    db.commit()
    return {"ok": True}

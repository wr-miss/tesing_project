from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.audit import write_audit
from app.db import get_db
from app.deps import actor, require_user
from app.models import Case, Checkpoint, FieldDef, NodeFieldValue, Scene, User
from app.services.access import project_id_for_entity, require_role
from app.services.attribution import stamp_updater
from app.services.columns import ensure_global_columns
from app.services.snapshots import bump_revision
from app.unique import touch

router = APIRouter()

_ENTITY = {
    "scene": Scene,
    "checkpoint": Checkpoint,
    "case": Case,
}


class NodeValueIn(BaseModel):
    fieldId: int
    value: object | None = None


def _get_node(db: Session, entity_type: str, entity_id: int):
    model = _ENTITY.get(entity_type)
    if not model:
        raise HTTPException(400, "invalid entityType")
    obj = db.get(model, entity_id)
    if not obj or getattr(obj, "deleted_at", None):
        raise HTTPException(404, f"{entity_type} not found")
    return obj


def _touch(obj) -> None:
    touch(obj)


def _values_payload(db: Session, entity_type: str, entity_id: int) -> list[dict]:
    rows = (
        db.query(NodeFieldValue)
        .filter(
            NodeFieldValue.entity_type == entity_type,
            NodeFieldValue.entity_id == entity_id,
        )
        .all()
    )
    return [{"fieldId": r.field_id, "value": r.value} for r in rows]


@router.get("/nodes/{entityType}/{entityId}/values")
def get_node_values(
    entityType: str, entityId: int, db: Session = Depends(get_db), user: User = Depends(require_user)
):
    pid = project_id_for_entity(db, entityType, entityId)
    require_role(db, user, pid, "view")
    _get_node(db, entityType, entityId)
    return _values_payload(db, entityType, entityId)


@router.put("/nodes/{entityType}/{entityId}/values")
def put_node_values(
    entityType: str,
    entityId: int,
    body: list[NodeValueIn],
    db: Session = Depends(get_db),
    who: str = Depends(actor),
    user: User = Depends(require_user),
):
    pid = project_id_for_entity(db, entityType, entityId)
    require_role(db, user, pid, "edit")
    obj = _get_node(db, entityType, entityId)
    ensure_global_columns(db)
    before = {
        r.field_id: r.value
        for r in db.query(NodeFieldValue).filter(
            NodeFieldValue.entity_type == entityType,
            NodeFieldValue.entity_id == entityId,
        )
    }
    for item in body:
        f = db.get(FieldDef, item.fieldId)
        if not f:
            raise HTTPException(404, f"field {item.fieldId} not found")
        if f.type == "system_datetime":
            raise HTTPException(400, f"field {f.key} is system-managed")
        row = (
            db.query(NodeFieldValue)
            .filter(
                NodeFieldValue.entity_type == entityType,
                NodeFieldValue.entity_id == entityId,
                NodeFieldValue.field_id == item.fieldId,
            )
            .first()
        )
        if row:
            row.value = item.value
        else:
            db.add(
                NodeFieldValue(
                    entity_type=entityType,
                    entity_id=entityId,
                    field_id=item.fieldId,
                    value=item.value,
                )
            )
    # 「更新时间」和 revision 用同一个判据：只有正文真的变了才动。
    # 否则每存一次空操作（前端失焦回写、重复提交同一个值）都会刷时间戳，
    # 历史批次的快照会「假过期」，「这条用例测完之后被改过」这个提示也就失去意义了。
    changed = any(before.get(i.fieldId) != i.value for i in body)
    if changed:
        _touch(obj)
        if entityType == "case" and isinstance(obj, Case):
            bump_revision(obj)
        stamp_updater(db, entityType, entityId, user.display_name)
    write_audit(
        db,
        entity_type=entityType,
        entity_id=entityId,
        action="update_values",
        actor=who,
        before=before,
        after={i.fieldId: i.value for i in body},
    )
    db.commit()
    return _values_payload(db, entityType, entityId)

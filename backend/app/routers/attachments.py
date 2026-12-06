"""截图附件接口。

- POST   /attachments/{entityType}/{entityId}/{fieldId}   上传一张（可重复调用，不限数量）
- POST   /attachments/query                               批量查询（表格一次取回本页全部缩略图）
- GET    /attachments/{id}/file                           取原图（内联展示，供 <img> 用）
- DELETE /attachments/{id}                                删除
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.audit import write_audit
from app.db import get_db
from app.deps import actor
from app.models import Attachment, Case, Checkpoint, FieldDef, Scene, utc_iso
from app.services.attachments import (
    ATTACHABLE_FIELD_KEYS,
    UPLOAD_DIR,
    delete_stored_file,
    save_image,
)
from app.services.columns import ensure_global_columns

router = APIRouter()

_ENTITY = {
    "scene": Scene,
    "checkpoint": Checkpoint,
    "case": Case,
}


class AttachmentQuery(BaseModel):
    entityType: str
    entityIds: list[int]
    # 不传则返回这些节点上的全部附件
    fieldKeys: list[str] | None = None


def _get_node(db: Session, entity_type: str, entity_id: int):
    model = _ENTITY.get(entity_type)
    if not model:
        raise HTTPException(400, "invalid entityType")
    obj = db.get(model, entity_id)
    if not obj or getattr(obj, "deleted_at", None):
        raise HTTPException(404, f"{entity_type} not found")
    return obj


def _resolve_field(db: Session, field_id: int) -> FieldDef:
    f = db.get(FieldDef, field_id)
    if not f:
        raise HTTPException(404, f"field {field_id} not found")
    if f.key not in ATTACHABLE_FIELD_KEYS:
        raise HTTPException(400, f"字段「{f.name}」不支持上传截图")
    return f


def _out(a: Attachment) -> dict:
    return {
        "id": a.id,
        "entityType": a.entity_type,
        "entityId": a.entity_id,
        "fieldId": a.field_id,
        "filename": a.filename,
        "mime": a.mime,
        "size": a.size,
        # 带 UTC 标记输出，前端才能换算成本地时间
        "createdAt": utc_iso(a.created_at),
    }


@router.post("/attachments/query")
def query_attachments(body: AttachmentQuery, db: Session = Depends(get_db)):
    """表格用：一次取回本页所有用例在指定字段上的附件，避免逐格请求。"""
    if not body.entityIds:
        return []
    q = db.query(Attachment).filter(
        Attachment.entity_type == body.entityType,
        Attachment.entity_id.in_([int(x) for x in body.entityIds]),
    )
    if body.fieldKeys:
        field_ids = [
            f.id
            for f in db.query(FieldDef).filter(FieldDef.key.in_(body.fieldKeys)).all()
        ]
        if not field_ids:
            return []
        q = q.filter(Attachment.field_id.in_(field_ids))
    return [_out(a) for a in q.order_by(Attachment.id).all()]


@router.post("/attachments/{entityType}/{entityId}/{fieldId}")
async def upload_attachment(
    entityType: str,
    entityId: int,
    fieldId: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    who: str = Depends(actor),
):
    _get_node(db, entityType, entityId)
    ensure_global_columns(db)
    field = _resolve_field(db, fieldId)

    stored_name, size, mime = await save_image(file)
    row = Attachment(
        entity_type=entityType,
        entity_id=entityId,
        field_id=fieldId,
        filename=file.filename or stored_name,
        stored_name=stored_name,
        mime=mime,
        size=size,
    )
    db.add(row)
    write_audit(
        db,
        entity_type=entityType,
        entity_id=entityId,
        action="add_attachment",
        actor=who,
        after={"field": field.key, "filename": row.filename, "size": size},
    )
    db.commit()
    db.refresh(row)
    return _out(row)


@router.get("/attachments/{attachment_id}/file")
def get_attachment_file(attachment_id: int, db: Session = Depends(get_db)):
    a = db.get(Attachment, attachment_id)
    if not a:
        raise HTTPException(404, "attachment not found")
    # 只取 basename，防止 stored_name 被污染后读到目录外文件
    path = UPLOAD_DIR / Path(a.stored_name).name
    if not path.exists():
        raise HTTPException(404, "图片文件已丢失")
    # 不传 filename：避免 Content-Disposition: attachment 导致 <img> 变成下载
    return FileResponse(path, media_type=a.mime or "application/octet-stream")


@router.delete("/attachments/{attachment_id}")
def delete_attachment(
    attachment_id: int,
    db: Session = Depends(get_db),
    who: str = Depends(actor),
):
    a = db.get(Attachment, attachment_id)
    if not a:
        raise HTTPException(404, "attachment not found")
    stored_name = a.stored_name
    write_audit(
        db,
        entity_type=a.entity_type,
        entity_id=a.entity_id,
        action="remove_attachment",
        actor=who,
        before={"filename": a.filename, "size": a.size},
    )
    db.delete(a)
    db.commit()
    delete_stored_file(stored_name)
    return {"ok": True}

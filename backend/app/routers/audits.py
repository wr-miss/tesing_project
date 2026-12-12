from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import AuditLog, utc_iso
from app.services.audit_scope import apply_audit_scope

router = APIRouter()

_RANGE_DAYS = {
    "week": 7,
    "month": 30,
    "quarter": 90,
}


@router.get("/audits")
def list_audits(
    entityType: str | None = None,
    entityId: int | None = None,
    requirementId: int | None = None,
    projectId: int | None = None,
    page: int = Query(1, ge=1),
    pageSize: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """编辑记录：默认全平台；可传 requirementId / projectId 只看当前范围。"""
    q = db.query(AuditLog)
    if entityType:
        q = q.filter(AuditLog.entity_type == entityType)
    if entityId is not None:
        q = q.filter(AuditLog.entity_id == entityId)
    if requirementId is not None:
        q = apply_audit_scope(q, db, requirement_id=requirementId)
    elif projectId is not None:
        q = apply_audit_scope(q, db, project_id=projectId)
    total = q.count()
    rows = q.order_by(AuditLog.id.desc()).offset((page - 1) * pageSize).limit(pageSize).all()
    # 显式序列化：created_at 是 naive UTC，直接交给 FastAPI 会吐出不带时区标记的串，
    # 前端按本地时间一显示就早 8 小时。
    items = [
        {
            "id": r.id,
            "entity_type": r.entity_type,
            "entity_id": r.entity_id,
            "action": r.action,
            "actor": r.actor,
            "before": r.before,
            "after": r.after,
            "created_at": utc_iso(r.created_at),
        }
        for r in rows
    ]
    return {"items": items, "total": total, "page": page, "pageSize": pageSize}


@router.delete("/audits")
def clear_audits(
    range: str = Query(..., pattern="^(week|month|quarter|all)$"),
    db: Session = Depends(get_db),
):
    """Hard-delete audit rows. Irreversible."""
    q = db.query(AuditLog)
    if range != "all":
        days = _RANGE_DAYS.get(range)
        if days is None:
            raise HTTPException(422, "invalid range")
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        # SQLite may store naive UTC; compare both ways
        q = q.filter(AuditLog.created_at >= cutoff.replace(tzinfo=None))
    deleted = q.delete(synchronize_session=False)
    db.commit()
    return {"deleted": deleted}

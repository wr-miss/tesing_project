from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.audit import write_audit
from app.db import get_db
from app.deps import actor
from app.services import recycle as bin

router = APIRouter()


@router.get("/recycle")
def list_recycle(
    entityType: str | None = None,
    page: int = Query(1, ge=1),
    pageSize: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    return bin.list_recycle(db, entityType, page, pageSize)


@router.post("/recycle/{entityType}/{id}/restore")
def restore_item(entityType: str, id: int, db: Session = Depends(get_db), who: str = Depends(actor)):
    rids = bin.restore_one(db, entityType, id)
    write_audit(db, entity_type=entityType, entity_id=id, action="restore", actor=who, after={"requirements": rids})
    db.commit()
    return {"ok": True, "requirementIds": rids}


@router.delete("/recycle/{entityType}/{id}")
def purge_item(entityType: str, id: int, db: Session = Depends(get_db), who: str = Depends(actor)):
    rids = bin.purge_one(db, entityType, id)
    write_audit(db, entity_type=entityType, entity_id=id, action="purge", actor=who, after={"requirements": rids})
    db.commit()
    return {"ok": True, "requirementIds": rids}


@router.post("/recycle/restore")
def restore_batch(body: dict, db: Session = Depends(get_db), who: str = Depends(actor)):
    items = body.get("items") or []
    done = []
    rids: list[int] = []
    for item in items:
        et = item.get("entityType") or item.get("entity_type")
        eid = item.get("id")
        if not et or not eid:
            continue
        rids.extend(bin.restore_one(db, et, int(eid)))
        write_audit(db, entity_type=et, entity_id=int(eid), action="restore", actor=who)
        done.append({"entityType": et, "id": int(eid)})
    db.commit()
    return {"ok": True, "restored": done, "requirementIds": sorted(set(rids))}


@router.post("/recycle/purge")
def purge_batch(body: dict, db: Session = Depends(get_db), who: str = Depends(actor)):
    items = body.get("items") or []
    # 父级先删；硬删会级联去掉子级，后续子级按「已不存在」跳过，避免整笔 404 回滚
    rank = {"project": 0, "requirement": 1, "scene": 2, "checkpoint": 3, "case": 4}
    parsed: list[tuple[str, int]] = []
    for item in items:
        et = item.get("entityType") or item.get("entity_type")
        eid = item.get("id")
        if not et or eid is None:
            continue
        parsed.append((str(et), int(eid)))
    parsed.sort(key=lambda x: (rank.get(x[0], 99), x[1]))

    done = []
    skipped = []
    for et, eid in parsed:
        try:
            rids = bin.purge_one(db, et, eid)
        except HTTPException as e:
            if e.status_code == 404:
                skipped.append({"entityType": et, "id": eid})
                continue
            raise
        write_audit(db, entity_type=et, entity_id=eid, action="purge", actor=who, after={"requirements": rids})
        done.append({"entityType": et, "id": eid, "requirementIds": rids})
    db.commit()
    return {"ok": True, "purged": done, "skipped": skipped}

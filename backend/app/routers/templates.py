from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.audit import write_audit
from app.db import get_db
from app.deps import actor
from app.models import FieldDef, Requirement, Template, Version
from app.schemas import FieldIn, FieldOrderItem, FieldPatch, NameIn
from app.unique import ensure_unique
from app.services.templates import (
    active_fields,
    get_or_404_template,
    override_version_template,
    requirement_template,
    slug_key,
)

router = APIRouter()


def _tpl_out(db: Session, t: Template, include_deleted: bool = False):
    fields = active_fields(db, t.id, include_deleted=include_deleted)
    return {
        "id": t.id,
        "scope": t.scope,
        "requirement_id": t.requirement_id,
        "version_id": t.version_id,
        "name": t.name,
        "source_template_id": t.source_template_id,
        "is_active": bool(getattr(t, "is_active", True)),
        "refCount": db.query(FieldDef).filter(FieldDef.template_id == t.id).count(),
        "fields": fields,
    }


@router.get("/requirements/{id}/templates")
def list_templates(id: int, db: Session = Depends(get_db)):
    if not db.get(Requirement, id):
        raise HTTPException(404, "requirement not found")
    rows = db.query(Template).filter(Template.requirement_id == id).order_by(Template.id).all()
    return [_tpl_out(db, t) for t in rows]


@router.post("/requirements/{id}/templates", status_code=201)
def create_template(id: int, body: NameIn, db: Session = Depends(get_db), who: str = Depends(actor)):
    if not db.get(Requirement, id):
        raise HTTPException(404, "requirement not found")
    existing = db.query(Template).filter(Template.requirement_id == id).count()
    t = Template(scope="requirement", requirement_id=id, name=body.name, is_active=(existing == 0))
    db.add(t)
    db.flush()
    write_audit(db, entity_type="template", entity_id=t.id, action="create", actor=who, after={"name": t.name})
    db.commit()
    db.refresh(t)
    return _tpl_out(db, t)


@router.get("/templates/{id}")
def get_template(id: int, includeDeleted: bool = False, db: Session = Depends(get_db)):
    t = get_or_404_template(db, id)
    return _tpl_out(db, t, include_deleted=includeDeleted)


@router.get("/templates/{id}/fields")
def list_fields(id: int, includeDeleted: bool = False, db: Session = Depends(get_db)):
    get_or_404_template(db, id)
    return active_fields(db, id, include_deleted=includeDeleted)


@router.post("/templates/{id}/fields", status_code=201)
def create_field(id: int, body: FieldIn, db: Session = Depends(get_db), who: str = Depends(actor)):
    get_or_404_template(db, id)
    ensure_unique(
        db,
        FieldDef,
        FieldDef.template_id == id,
        FieldDef.name == body.name,
        FieldDef.deleted_at.is_(None),
        message="同一模板下字段名不可重复",
    )
    key = body.key or slug_key(body.name)
    f = FieldDef(template_id=id, name=body.name, key=key, type=body.type, options=body.options, sort=body.sort)
    db.add(f)
    db.flush()
    write_audit(
        db,
        entity_type="field",
        entity_id=f.id,
        action="create",
        actor=who,
        after={"name": f.name, "type": f.type, "template_id": id},
    )
    db.commit()
    db.refresh(f)
    return f


@router.patch("/templates/{id}/fields/{fieldId}")
def patch_field(id: int, fieldId: int, body: FieldPatch, db: Session = Depends(get_db), who: str = Depends(actor)):
    f = db.get(FieldDef, fieldId)
    if not f or f.template_id != id:
        raise HTTPException(404, "field not found")
    before = {"name": f.name, "type": f.type, "options": f.options, "sort": f.sort}
    if body.name is not None:
        ensure_unique(
            db,
            FieldDef,
            FieldDef.template_id == id,
            FieldDef.name == body.name,
            FieldDef.deleted_at.is_(None),
            message="同一模板下字段名不可重复",
            exclude_id=f.id,
        )
        f.name = body.name
    if body.type is not None:
        f.type = body.type
    if body.options is not None:
        f.options = body.options
    if body.sort is not None:
        f.sort = body.sort
    if getattr(body, 'width', None) is not None:
        f.width = body.width
    write_audit(db, entity_type="field", entity_id=f.id, action="update", actor=who, before=before, after={"name": f.name, "type": f.type})
    db.commit()
    db.refresh(f)
    return f


@router.put("/templates/{id}/fields/order")
def order_fields(id: int, body: list[FieldOrderItem], db: Session = Depends(get_db), who: str = Depends(actor)):
    get_or_404_template(db, id)
    for item in body:
        f = db.get(FieldDef, item.id)
        if f and f.template_id == id:
            f.sort = item.sort
    write_audit(db, entity_type="template", entity_id=id, action="reorder_fields", actor=who, after={"order": [i.model_dump() for i in body]})
    db.commit()
    return active_fields(db, id)


@router.delete("/templates/{id}/fields/{fieldId}")
def soft_delete_field(id: int, fieldId: int, db: Session = Depends(get_db), who: str = Depends(actor)):
    f = db.get(FieldDef, fieldId)
    if not f or f.template_id != id:
        raise HTTPException(404, "field not found")
    if f.deleted_at is None:
        f.deleted_at = datetime.now(timezone.utc)
        write_audit(db, entity_type="field", entity_id=f.id, action="soft_delete", actor=who, before={"name": f.name})
        db.commit()
    return f


@router.post("/templates/{id}/fields/{fieldId}/restore")
def restore_field(id: int, fieldId: int, db: Session = Depends(get_db), who: str = Depends(actor)):
    f = db.get(FieldDef, fieldId)
    if not f or f.template_id != id:
        raise HTTPException(404, "field not found")
    f.deleted_at = None
    write_audit(db, entity_type="field", entity_id=f.id, action="restore", actor=who, after={"name": f.name})
    db.commit()
    db.refresh(f)
    return f


@router.post("/versions/{id}/template/override", status_code=201)
def override_template(id: int, db: Session = Depends(get_db), who: str = Depends(actor)):
    version = db.get(Version, id)
    if not version:
        raise HTTPException(404, "version not found")
    t = override_version_template(db, version)
    write_audit(
        db,
        entity_type="template",
        entity_id=t.id,
        action="override",
        actor=who,
        after={"version_id": version.id, "source_template_id": t.source_template_id},
    )
    db.commit()
    db.refresh(t)
    return _tpl_out(db, t, include_deleted=True)


from app.models import CaseFieldValue


@router.patch("/templates/{id}")
def patch_template(id: int, body: NameIn, db: Session = Depends(get_db), who: str = Depends(actor)):
    t = get_or_404_template(db, id)
    t.name = body.name
    write_audit(db, entity_type="template", entity_id=t.id, action="update", actor=who, after={"name": t.name})
    db.commit()
    db.refresh(t)
    return _tpl_out(db, t)


@router.post("/templates/{id}/activate")
def activate_template(id: int, db: Session = Depends(get_db), who: str = Depends(actor)):
    t = get_or_404_template(db, id)
    for other in db.query(Template).filter(Template.requirement_id == t.requirement_id):
        other.is_active = other.id == t.id
    write_audit(db, entity_type="template", entity_id=t.id, action="activate", actor=who)
    db.commit()
    return _tpl_out(db, t)


@router.delete("/templates/{id}")
def delete_template(id: int, db: Session = Depends(get_db), who: str = Depends(actor)):
    t = get_or_404_template(db, id)
    field_ids = [f.id for f in db.query(FieldDef).filter(FieldDef.template_id == t.id)]
    used = 0
    if field_ids:
        used = db.query(CaseFieldValue).filter(CaseFieldValue.field_id.in_(field_ids)).count()
    if getattr(t, "is_active", False) or used:
        raise HTTPException(409, "模板已被需求引用，不能删除")
    siblings = db.query(Template).filter(Template.requirement_id == t.requirement_id, Template.id != t.id).count()
    if siblings == 0:
        raise HTTPException(409, "模板已被需求引用，不能删除")
    write_audit(db, entity_type="template", entity_id=t.id, action="delete", actor=who, before={"name": t.name})
    db.delete(t)
    db.commit()
    return {"ok": True}

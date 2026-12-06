from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import FieldDef, Template, Version


def requirement_template(db: Session, requirement_id: int) -> Template | None:
    q = db.query(Template).filter(Template.requirement_id == requirement_id, Template.scope == "requirement")
    active = q.filter(Template.is_active.is_(True)).first()
    return active or q.first()


def version_template(db: Session, version: Version) -> Template | None:
    if version.template_overridden:
        return (
            db.query(Template)
            .filter(Template.version_id == version.id, Template.scope == "version")
            .first()
        )
    return requirement_template(db, version.requirement_id)


def get_or_404_template(db: Session, template_id: int) -> Template:
    t = db.get(Template, template_id)
    if not t:
        raise HTTPException(404, "template not found")
    return t


def active_fields(db: Session, template_id: int, include_deleted: bool = False) -> list[FieldDef]:
    q = db.query(FieldDef).filter(FieldDef.template_id == template_id)
    if not include_deleted:
        q = q.filter(FieldDef.deleted_at.is_(None))
    return q.order_by(FieldDef.sort, FieldDef.id).all()


def override_version_template(db: Session, version: Version) -> Template:
    if version.template_overridden:
        existing = version_template(db, version)
        if existing:
            return existing
    src = requirement_template(db, version.requirement_id)
    if not src:
        raise HTTPException(400, "requirement has no template to override")
    copy = Template(
        scope="version",
        requirement_id=version.requirement_id,
        version_id=version.id,
        name=f"{src.name}@{version.name}",
        source_template_id=src.id,
    )
    db.add(copy)
    db.flush()
    for f in active_fields(db, src.id, include_deleted=True):
        db.add(
            FieldDef(
                template_id=copy.id,
                name=f.name,
                key=f.key,
                type=f.type,
                options=f.options,
                sort=f.sort,
                deleted_at=f.deleted_at,
            )
        )
    version.template_overridden = True
    db.flush()
    return copy


def slug_key(name: str) -> str:
    raw = "".join(ch if ch.isalnum() else "_" for ch in name.strip())
    return (raw or "field").lower()[:80]

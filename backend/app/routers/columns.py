from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import require_user
from app.models import FieldDef, NodeFieldValue, User
from app.services.access import require_any_manage
from app.services.columns import FIXED_KEYS, ensure_global_columns

router = APIRouter()


class OrderItem(BaseModel):
    id: int
    sort: int


class HiddenItem(BaseModel):
    id: int
    hidden: bool


class OptionsItem(BaseModel):
    id: int
    options: list | None = None


class ColumnSettingsPatch(BaseModel):
    order: list[OrderItem] | None = None
    hidden: list[HiddenItem] | None = None
    options: list[OptionsItem] | None = None


def _field_out(f: FieldDef) -> dict:
    return {
        "id": f.id,
        "key": f.key,
        "name": f.name,
        "type": f.type,
        "options": f.options,
        "sort": f.sort,
        "width": f.width,
        "hidden": bool(f.hidden),
    }


def _clear_removed_options(db: Session, field: FieldDef, old_opts: list | None, new_opts: list | None) -> None:
    old_set = set(old_opts or [])
    new_set = set(new_opts or [])
    removed = old_set - new_set
    if not removed:
        return
    rows = db.query(NodeFieldValue).filter(NodeFieldValue.field_id == field.id).all()
    for row in rows:
        if field.type == "single":
            if row.value in removed:
                row.value = None
        elif field.type == "multi":
            if isinstance(row.value, list):
                kept = [x for x in row.value if x not in removed]
                row.value = kept or None
            elif row.value in removed:
                row.value = None


@router.get("/column-settings")
def get_column_settings(db: Session = Depends(get_db)):
    fields = ensure_global_columns(db)
    return {"fields": [_field_out(f) for f in fields]}


@router.patch("/column-settings")
def patch_column_settings(
    body: ColumnSettingsPatch, db: Session = Depends(get_db), user: User = Depends(require_user)
):
    require_any_manage(db, user)
    ensure_global_columns(db)
    if body.order:
        for item in body.order:
            f = db.get(FieldDef, item.id)
            if not f or f.key not in FIXED_KEYS:
                raise HTTPException(404, f"field {item.id} not found")
            f.sort = item.sort
    if body.hidden:
        for item in body.hidden:
            f = db.get(FieldDef, item.id)
            if not f or f.key not in FIXED_KEYS:
                raise HTTPException(404, f"field {item.id} not found")
            f.hidden = item.hidden
    if body.options:
        for item in body.options:
            f = db.get(FieldDef, item.id)
            if not f or f.key not in FIXED_KEYS:
                raise HTTPException(404, f"field {item.id} not found")
            if f.type not in ("single", "multi"):
                raise HTTPException(400, f"field {f.key} does not support options")
            old = list(f.options or [])
            f.options = item.options
            _clear_removed_options(db, f, old, item.options)
    db.commit()
    fields = (
        db.query(FieldDef)
        .filter(FieldDef.key.in_(FIXED_KEYS))
        .order_by(FieldDef.sort, FieldDef.id)
        .all()
    )
    return {"fields": [_field_out(f) for f in fields]}

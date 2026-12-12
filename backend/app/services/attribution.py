"""创建人 / 更新人自动写入（使用登录用户的展示名）。"""

from sqlalchemy.orm import Session

from app.models import FieldDef, NodeFieldValue


def _field(db: Session, key: str) -> FieldDef | None:
    return db.query(FieldDef).filter(FieldDef.key == key).first()


def _ensure_option(db: Session, field: FieldDef, label: str) -> None:
    opts = list(field.options or [])
    if label not in opts:
        field.options = opts + [label]


def _set_value(db: Session, entity_type: str, entity_id: int, field_id: int, value: str) -> None:
    row = (
        db.query(NodeFieldValue)
        .filter(
            NodeFieldValue.entity_type == entity_type,
            NodeFieldValue.entity_id == entity_id,
            NodeFieldValue.field_id == field_id,
        )
        .first()
    )
    if row:
        row.value = value
    else:
        db.add(
            NodeFieldValue(
                entity_type=entity_type,
                entity_id=entity_id,
                field_id=field_id,
                value=value,
            )
        )


def stamp_creator(db: Session, entity_type: str, entity_id: int, display_name: str) -> None:
    if entity_type != "case":
        return
    field = _field(db, "creator")
    if not field:
        return
    _ensure_option(db, field, display_name)
    _set_value(db, entity_type, entity_id, field.id, display_name)


def stamp_updater(db: Session, entity_type: str, entity_id: int, display_name: str) -> None:
    if entity_type != "case":
        return
    field = _field(db, "updater")
    if not field:
        return
    _ensure_option(db, field, display_name)
    _set_value(db, entity_type, entity_id, field.id, display_name)
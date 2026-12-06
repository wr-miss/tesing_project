from __future__ import annotations

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.models import Attachment, FieldDef, NodeFieldValue

FIXED_FIELD_SPECS: list[dict] = [
    {"key": "precondition", "name": "前置条件", "type": "text", "options": None},
    {"key": "steps", "name": "测试步骤", "type": "text", "options": None},
    {"key": "expected", "name": "预期结果", "type": "text", "options": None},
    {"key": "test_data", "name": "测试数据", "type": "text", "options": None},
    {"key": "priority", "name": "优先级", "type": "single", "options": ["P0", "P1", "P2", "P3"]},
    {"key": "platforms", "name": "涉及端", "type": "multi", "options": ["Web", "iOS", "Android"]},
    {"key": "versions", "name": "涉及版本", "type": "multi", "options": []},
    {"key": "result", "name": "测试结果", "type": "single", "options": ["通过", "失败", "阻塞", "未测"]},
    {"key": "module", "name": "所属模块", "type": "single", "options": []},
    {"key": "updater", "name": "更新人", "type": "single", "options": []},
    {"key": "updated_at", "name": "更新时间", "type": "system_datetime", "options": None},
    {"key": "remark", "name": "备注", "type": "text", "options": None},
    {"key": "creator", "name": "创建人", "type": "single", "options": []},
    {"key": "created_at", "name": "创建时间", "type": "system_datetime", "options": None},
]

FIXED_KEYS = {s["key"] for s in FIXED_FIELD_SPECS}


def wipe_legacy_templates(db: Session) -> None:
    """Hard-delete legacy template / case_field_values rows if tables still exist."""
    bind = db.get_bind()
    insp = inspect(bind)
    tables = set(insp.get_table_names())
    with bind.connect() as conn:
        if "case_field_values" in tables:
            conn.execute(text("DELETE FROM case_field_values"))
        if "field_defs" in tables and "templates" in tables:
            # old schema had template_id; wipe all field_defs that are not yet global keys
            cols = {c["name"] for c in insp.get_columns("field_defs")}
            if "template_id" in cols:
                conn.execute(text("DELETE FROM field_defs"))
        if "templates" in tables:
            conn.execute(text("DELETE FROM templates"))
        conn.commit()


def ensure_global_columns(db: Session) -> list[FieldDef]:
    wipe_legacy_templates(db)
    rows = db.query(FieldDef).all()
    existing = {f.key: f for f in rows}

    # 新增内置字段时，先给它在既有顺序里腾出位置：把锚点及其后的已有字段整体后移一位。
    # 只做整体平移、不改动相对次序，因此用户在「字段设置」里自定义的排序与隐藏都不受影响。
    # 全新库 rows 为空，自然落位，无需平移。
    new_indices = [i for i, spec in enumerate(FIXED_FIELD_SPECS) if spec["key"] not in existing]
    if new_indices:
        anchor = min(new_indices)
        for f in rows:
            if f.sort is not None and f.sort >= anchor:
                f.sort += 1

    out: list[FieldDef] = []
    for i, spec in enumerate(FIXED_FIELD_SPECS):
        f = existing.get(spec["key"])
        if not f:
            f = FieldDef(
                key=spec["key"],
                name=spec["name"],
                type=spec["type"],
                options=spec["options"],
                sort=i,
                hidden=False,
            )
            db.add(f)
        else:
            f.name = spec["name"]
            f.type = spec["type"]
            if f.sort is None:
                f.sort = i
            if f.options is None and spec["options"] is not None:
                f.options = spec["options"]
        out.append(f)
    db.flush()

    stale = [f for f in db.query(FieldDef).all() if f.key not in FIXED_KEYS]
    for f in stale:
        db.query(NodeFieldValue).filter(NodeFieldValue.field_id == f.id).delete()
        # 附件以 field_defs 为外键（连接层开了 PRAGMA foreign_keys=ON），
        # 必须先清元数据再删字段，否则删字段会直接抛外键约束错误。
        db.query(Attachment).filter(Attachment.field_id == f.id).delete()
        db.delete(f)

    db.commit()
    return (
        db.query(FieldDef)
        .filter(FieldDef.key.in_(FIXED_KEYS))
        .order_by(FieldDef.sort, FieldDef.id)
        .all()
    )

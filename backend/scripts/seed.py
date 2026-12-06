"""Seed a demo project / requirement / cases (v0.8 global columns)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import Base, SessionLocal, engine
from app.models import (
    Case,
    Checkpoint,
    NodeFieldValue,
    Project,
    Requirement,
    Scene,
)
from app.services.columns import ensure_global_columns

Base.metadata.create_all(bind=engine)
db = SessionLocal()

if db.query(Project).first():
    print("already seeded")
    db.close()
    raise SystemExit(0)

fields = {f.key: f for f in ensure_global_columns(db)}

p = Project(name="示例项目")
db.add(p)
db.flush()
req = Requirement(project_id=p.id, name="登录需求")
db.add(req)
db.flush()
scene = Scene(requirement_id=req.id, code="SC-001", name="登录", sort=0)
db.add(scene)
db.flush()
cp = Checkpoint(scene_id=scene.id, name="账号密码校验", sort=0)
db.add(cp)
db.flush()
case = Case(checkpoint_id=cp.id, code="TC-001", name="错误密码不可登录", sort=0)
db.add(case)
db.flush()

db.add(
    NodeFieldValue(
        entity_type="case",
        entity_id=case.id,
        field_id=fields["precondition"].id,
        value="已打开登录页",
    )
)
db.add(
    NodeFieldValue(
        entity_type="case",
        entity_id=case.id,
        field_id=fields["steps"].id,
        value="输入错误密码并提交",
    )
)
db.add(
    NodeFieldValue(
        entity_type="case",
        entity_id=case.id,
        field_id=fields["expected"].id,
        value="提示密码错误",
    )
)
db.add(
    NodeFieldValue(
        entity_type="case",
        entity_id=case.id,
        field_id=fields["priority"].id,
        value="P0",
    )
)

db.commit()
print(f"seeded project={p.id} requirement={req.id} case={case.id}")
db.close()

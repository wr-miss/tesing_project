import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import inspect, text

from app.db import SessionLocal, engine
from app.models import Requirement
from app.unique import renumber_cases

with engine.connect() as conn:
    cols = [c["name"] for c in inspect(engine).get_columns("templates")]
    if "is_active" not in cols:
        conn.execute(text("ALTER TABLE templates ADD COLUMN is_active BOOLEAN DEFAULT 1"))
        conn.commit()
        print("added templates.is_active")
    else:
        print("is_active exists")

db = SessionLocal()
# ensure one active per requirement
from app.models import Template
reqs = {t.requirement_id for t in db.query(Template).all()}
for rid in reqs:
    rows = db.query(Template).filter(Template.requirement_id == rid).order_by(Template.id).all()
    if not any(getattr(r, "is_active", False) for r in rows) and rows:
        rows[0].is_active = True
    n = renumber_cases(db, rid)
    print(f"req {rid} renumbered {n}")
db.commit()
db.close()
print("done")

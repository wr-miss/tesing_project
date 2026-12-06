"""Add cases.code and backfill case-00N per requirement."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import inspect, text

from app.db import engine

with engine.connect() as conn:
    cols = [c["name"] for c in inspect(engine).get_columns("cases")]
    if "code" not in cols:
        conn.execute(text("ALTER TABLE cases ADD COLUMN code VARCHAR(40)"))
        conn.commit()
        print("added cases.code")
    else:
        print("cases.code already exists")

# backfill
from app.db import SessionLocal
from app.models import Case, Checkpoint, Scene

db = SessionLocal()
by_req: dict[int, list] = {}
for case in db.query(Case).all():
    cp = db.get(Checkpoint, case.checkpoint_id)
    if not cp:
        continue
    scene = db.get(Scene, cp.scene_id)
    if not scene:
        continue
    by_req.setdefault(scene.requirement_id, []).append(case)
for rid, cases in by_req.items():
    n = 0
    for case in sorted(cases, key=lambda c: c.id):
        if case.code and str(case.code).lower().startswith("case-"):
            tail = str(case.code).split("-", 1)[-1]
            if tail.isdigit():
                n = max(n, int(tail))
    for case in sorted(cases, key=lambda c: c.id):
        if not case.code:
            n += 1
            case.code = f"case-{n:03d}"
db.commit()
print("backfilled")
db.close()

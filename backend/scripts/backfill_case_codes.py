"""Fill any cases.code that is NULL / empty / 'null'."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text

from app.db import SessionLocal, engine
from app.models import Case, Checkpoint, Scene


def needs(code) -> bool:
    if code is None:
        return True
    s = str(code).strip().lower()
    return s in ("", "null", "none")


db = SessionLocal()
# raw count first
with engine.connect() as conn:
    n_null = conn.execute(text("SELECT COUNT(*) FROM cases WHERE code IS NULL OR TRIM(code) = '' OR lower(code) = 'null'")).scalar()
    print("raw_null_or_empty", n_null)

by_req: dict[int, list] = {}
orphans = []
for case in db.query(Case).all():
    cp = db.get(Checkpoint, case.checkpoint_id)
    scene = db.get(Scene, cp.scene_id) if cp else None
    if not scene:
        orphans.append(case)
        continue
    by_req.setdefault(scene.requirement_id, []).append(case)

filled = 0
for rid, cases in by_req.items():
    n = 0
    for case in sorted(cases, key=lambda c: c.id):
        if not needs(case.code) and str(case.code).lower().startswith("case-"):
            tail = str(case.code).split("-", 1)[-1]
            if tail.isdigit():
                n = max(n, int(tail))
    for case in sorted(cases, key=lambda c: c.id):
        if needs(case.code):
            n += 1
            case.code = f"case-{n:03d}"
            filled += 1
n = 0
for case in orphans:
    if needs(case.code):
        n += 1
        case.code = f"case-{n:03d}"
        filled += 1
db.commit()
left = sum(1 for c in db.query(Case).all() if needs(c.code))
print("filled", filled, "remaining_need", left)
db.close()

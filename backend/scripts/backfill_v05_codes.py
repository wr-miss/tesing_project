import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import SessionLocal
from app.models import Requirement
from app.unique import renumber_requirement

db = SessionLocal()
n = 0
for req in db.query(Requirement).filter(Requirement.deleted_at.is_(None)).all():
    stats = renumber_requirement(db, req.id)
    print(f"req {req.id} scenes={stats['scenes']} cases={stats['cases']}")
    n += 1
db.commit()
db.close()
print(f"done requirements={n}")

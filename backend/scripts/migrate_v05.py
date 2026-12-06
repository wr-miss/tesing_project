import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import inspect, text

from app.db import engine

TABLES = ("projects", "requirements", "scenes", "checkpoints", "cases")

with engine.connect() as conn:
    insp = inspect(engine)
    for table in TABLES:
        cols = [c["name"] for c in insp.get_columns(table)]
        if "deleted_at" not in cols:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN deleted_at DATETIME"))
            print(f"added {table}.deleted_at")
        else:
            print(f"{table}.deleted_at exists")
    conn.commit()
print("done")

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import inspect, text

from app.db import engine

with engine.connect() as conn:
    cols = [c["name"] for c in inspect(engine).get_columns("cases")]
    if "created_at" not in cols:
        conn.execute(text("ALTER TABLE cases ADD COLUMN created_at DATETIME"))
        print("added cases.created_at")
    else:
        print("created_at exists")
    if "updated_at" not in cols:
        conn.execute(text("ALTER TABLE cases ADD COLUMN updated_at DATETIME"))
        print("added cases.updated_at")
    else:
        print("updated_at exists")
    conn.execute(text("UPDATE cases SET created_at = CURRENT_TIMESTAMP WHERE created_at IS NULL"))
    conn.execute(text("UPDATE cases SET updated_at = COALESCE(updated_at, created_at, CURRENT_TIMESTAMP) WHERE updated_at IS NULL"))
    conn.commit()
print("done")

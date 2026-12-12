import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ["DATABASE_URL"] = "sqlite:///" + str(ROOT / "data" / "test.db").replace("\\", "/")

from app.db import Base, engine  # noqa: E402
from app.services.schema import (  # noqa: E402
    drop_obsolete_asset_tables,
    ensure_requirement_groups_schema,
    ensure_requirement_name_alive_unique,
)

drop_obsolete_asset_tables(engine)
Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)

from app.db import SessionLocal  # noqa: E402
from app.services.columns import ensure_global_columns  # noqa: E402

_db = SessionLocal()
try:
    ensure_global_columns(_db)
    _db.commit()
finally:
    _db.close()
ensure_requirement_groups_schema(engine)
ensure_requirement_name_alive_unique(engine)

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ["DATABASE_URL"] = "sqlite:///" + str(ROOT / "data" / "test.db").replace("\\", "/")

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.services.bootstrap import bootstrap_database  # noqa: E402
from app.services.schema import drop_obsolete_asset_tables  # noqa: E402

drop_obsolete_asset_tables(engine)
Base.metadata.drop_all(bind=engine)
bootstrap_database(engine, SessionLocal)

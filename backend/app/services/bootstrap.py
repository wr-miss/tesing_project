"""Database bootstrap & idempotent schema migration entrypoint.

Single source of truth shared by FastAPI lifespan startup, pytest setup, and
future Alembic/CLI tooling so the initialization ordering cannot drift.
"""

from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.services.codes import (
    ensure_code_indexes,
    ensure_code_schema,
    migrate_permanent_codes,
    rebuild_legacy_execution_table,
)
from app.services.columns import ensure_global_columns
from app.services.project_groups import ensure_groups_for_all_projects
from app.services.schema import (
    drop_obsolete_asset_tables,
    ensure_project_permissions_schema,
    ensure_requirement_groups_schema,
    ensure_requirement_name_alive_unique,
    ensure_test_runs_platforms,
    sweep_orphan_node_rows,
)


def bootstrap_database(engine: Engine, session_factory: sessionmaker) -> None:
    """Initialize tables and apply idempotent legacy schema patches in order.

    Order matters:
      1) Drop obsolete asset tables
      2) Rebuild legacy execution_results skeleton (must precede create_all)
      3) create_all for missing tables (test_runs / new execution_results)
      4) Add missing columns and backfill existing tables
      5) Sweep orphan field values / attachments (SQLite may reuse deleted IDs)
      6) Seed global columns, migrate permanent SC-/TC- codes, ensure user groups
      7) Create scoped unique indexes (must follow code deduplication/migration)
    """
    drop_obsolete_asset_tables(engine)
    rebuild_legacy_execution_table(engine)
    Base.metadata.create_all(bind=engine)
    ensure_requirement_groups_schema(engine)
    ensure_project_permissions_schema(engine)
    ensure_requirement_name_alive_unique(engine)
    ensure_test_runs_platforms(engine)
    ensure_code_schema(engine)
    sweep_orphan_node_rows(engine)

    db = session_factory()
    try:
        ensure_global_columns(db)
        migrate_permanent_codes(db)
        ensure_groups_for_all_projects(db)
        db.commit()
    finally:
        db.close()

    ensure_code_indexes(engine)

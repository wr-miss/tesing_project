"""SQLite schema ensure helpers for additive migrations create_all cannot apply."""

from sqlalchemy import inspect, text


def ensure_requirement_groups_schema(engine) -> None:
    """Create requirement_groups if missing; ALTER requirements for group_id when absent."""
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    with engine.begin() as conn:
        if "requirement_groups" not in tables:
            conn.execute(
                text(
                    """
                    CREATE TABLE requirement_groups (
                        id INTEGER NOT NULL PRIMARY KEY,
                        project_id INTEGER NOT NULL,
                        name VARCHAR(200) NOT NULL,
                        sort INTEGER DEFAULT 0,
                        created_at DATETIME,
                        FOREIGN KEY(project_id) REFERENCES projects (id)
                    )
                    """
                )
            )
        req_cols = {c["name"] for c in insp.get_columns("requirements")} if "requirements" in tables else set()
        if "requirements" in tables and "group_id" not in req_cols:
            conn.execute(text("ALTER TABLE requirements ADD COLUMN group_id INTEGER"))
        # 嵌套分组：老库补 parent_id 列（ADD COLUMN 带自引用 FK 在 SQLite 里合法，默认 NULL）
        if "requirement_groups" in tables:
            grp_cols = {c["name"] for c in insp.get_columns("requirement_groups")}
            if "parent_id" not in grp_cols:
                conn.execute(
                    text(
                        "ALTER TABLE requirement_groups ADD COLUMN parent_id INTEGER "
                        "REFERENCES requirement_groups (id)"
                    )
                )


def ensure_test_runs_platforms(engine) -> None:
    """老库的 test_runs 补 platforms 列（执行端多选，JSON 数组存 TEXT）。"""
    insp = inspect(engine)
    if "test_runs" not in set(insp.get_table_names()):
        return
    cols = {c["name"] for c in insp.get_columns("test_runs")}
    if "platforms" not in cols:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE test_runs ADD COLUMN platforms JSON"))


def drop_obsolete_asset_tables(engine) -> None:
    """全局资产（接口/库表）功能已下线：清理遗留表，避免残留外键与脏表。"""
    insp = inspect(engine)
    existing = set(insp.get_table_names())
    obsolete_tables = ["case_api_links", "case_db_links", "api_endpoints", "db_objects"]
    with engine.begin() as conn:
        conn.execute(text("PRAGMA foreign_keys=OFF"))
        for table in obsolete_tables:
            if table in existing:
                conn.execute(text(f"DROP TABLE IF EXISTS {table}"))
        conn.execute(text("PRAGMA foreign_keys=ON"))


def sweep_orphan_node_rows(engine) -> dict:
    """清理孤儿字段值与附件（宿主实体已不存在）。

    这不是洁癖。SQLite 主键是 `max(rowid)+1` —— **删掉最大那条后，新行会复用
    它的 id**。所以孤儿行不只是垃圾：新实体会撞上旧孤儿，轻则唯一约束报错，
    重则在不带约束的路径上静默读到上一条实体留下的数据。

    `services/recycle.py` 的 `purge_*` 已经会主动清理，这里是**兜底**：
    修掉历史遗留，并堵住任何漏掉的删除路径。
    """
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    out = {"node_field_values": 0, "attachments": 0}
    if "cases" not in tables:
        return out
    hosts = (("case", "cases"), ("checkpoint", "checkpoints"), ("scene", "scenes"))
    with engine.begin() as conn:
        for table in ("node_field_values", "attachments"):
            if table not in tables:
                continue
            for etype, host in hosts:
                res = conn.execute(
                    text(
                        f"DELETE FROM {table} WHERE entity_type = :t "
                        f"AND entity_id NOT IN (SELECT id FROM {host})"
                    ),
                    {"t": etype},
                )
                out[table] += res.rowcount or 0
    return out


def ensure_requirement_name_alive_unique(engine) -> None:
    """需求名唯一仅约束未删除行：回收站同名可再建/再导入。"""
    insp = inspect(engine)
    if "requirements" not in insp.get_table_names():
        return

    with engine.connect() as conn:
        ddl = (
            conn.execute(
                text("SELECT sql FROM sqlite_master WHERE type='table' AND name='requirements'")
            ).scalar()
            or ""
        )
        has_alive_idx = (
            conn.execute(
                text(
                    "SELECT 1 FROM sqlite_master WHERE type='index' AND name='uq_req_name_alive'"
                )
            ).scalar()
            is not None
        )

    # 表级 UNIQUE(project_id, name) 仍在 → 必须重建；仅缺部分唯一索引时补建
    ddl_u = ddl.upper().replace(" ", "")
    table_has_name_unique = "UNIQUE(PROJECT_ID,NAME)" in ddl_u or "UNIQUE(NAME,PROJECT_ID)" in ddl_u
    # 兼容带约束名的写法：CONSTRAINT uq_req_name UNIQUE (project_id, name)
    if "UQ_REQ_NAME" in ddl_u and "UNIQUE" in ddl_u:
        table_has_name_unique = True

    if has_alive_idx and not table_has_name_unique:
        return

    if not table_has_name_unique and not has_alive_idx:
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    CREATE UNIQUE INDEX IF NOT EXISTS uq_req_name_alive
                    ON requirements (project_id, name)
                    WHERE deleted_at IS NULL
                    """
                )
            )
        return

    # 重建去表级 UNIQUE
    with engine.begin() as conn:
        conn.execute(text("PRAGMA foreign_keys=OFF"))
        conn.execute(
            text(
                """
                CREATE TABLE requirements__new (
                    id INTEGER NOT NULL PRIMARY KEY,
                    project_id INTEGER NOT NULL,
                    group_id INTEGER,
                    name VARCHAR(200) NOT NULL,
                    created_at DATETIME,
                    deleted_at DATETIME,
                    FOREIGN KEY(project_id) REFERENCES projects (id),
                    FOREIGN KEY(group_id) REFERENCES requirement_groups (id)
                )
                """
            )
        )
        cols = {c["name"] for c in inspect(conn).get_columns("requirements")}
        if "group_id" in cols:
            conn.execute(
                text(
                    """
                    INSERT INTO requirements__new (id, project_id, group_id, name, created_at, deleted_at)
                    SELECT id, project_id, group_id, name, created_at, deleted_at FROM requirements
                    """
                )
            )
        else:
            conn.execute(
                text(
                    """
                    INSERT INTO requirements__new (id, project_id, group_id, name, created_at, deleted_at)
                    SELECT id, project_id, NULL, name, created_at, deleted_at FROM requirements
                    """
                )
            )
        conn.execute(text("DROP TABLE requirements"))
        conn.execute(text("ALTER TABLE requirements__new RENAME TO requirements"))
        conn.execute(
            text(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS uq_req_name_alive
                ON requirements (project_id, name)
                WHERE deleted_at IS NULL
                """
            )
        )
        conn.execute(text("PRAGMA foreign_keys=ON"))


def ensure_project_permissions_schema(engine) -> None:
    """项目用户组与成员-组关联表（create_all 之外的老库补建）。"""
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    with engine.begin() as conn:
        if "project_user_groups" not in tables:
            conn.execute(
                text(
                    """
                    CREATE TABLE project_user_groups (
                        id INTEGER NOT NULL PRIMARY KEY,
                        project_id INTEGER NOT NULL,
                        name VARCHAR(64) NOT NULL,
                        is_system BOOLEAN NOT NULL DEFAULT 0,
                        permissions TEXT NOT NULL DEFAULT '[]',
                        FOREIGN KEY(project_id) REFERENCES projects (id),
                        UNIQUE (project_id, name)
                    )
                    """
                )
            )
        if "project_member_groups" not in tables:
            conn.execute(
                text(
                    """
                    CREATE TABLE project_member_groups (
                        id INTEGER NOT NULL PRIMARY KEY,
                        project_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        group_id INTEGER NOT NULL,
                        FOREIGN KEY(project_id) REFERENCES projects (id),
                        FOREIGN KEY(user_id) REFERENCES users (id),
                        FOREIGN KEY(group_id) REFERENCES project_user_groups (id),
                        UNIQUE (project_id, user_id, group_id)
                    )
                    """
                )
            )

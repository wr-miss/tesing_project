from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import APP_VERSION, check_security_settings, settings
from app.db import Base, SessionLocal, engine
from app.auth_middleware import auth_middleware
from app.routers import (
    attachments,
    audits,
    auth,
    cases,
    columns,
    exports,
    groups,
    imports,
    members,
    permission_groups,
    nodes,
    recycle,
    runs,
    tree,
)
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

app = FastAPI(title="低代码测试平台", version=APP_VERSION)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.middleware("http")(auth_middleware)

app.include_router(auth.router)
app.include_router(members.router)
app.include_router(permission_groups.router)
app.include_router(tree.router)
app.include_router(groups.router)
app.include_router(columns.router)
app.include_router(nodes.router)
app.include_router(attachments.router)
app.include_router(cases.router)
app.include_router(runs.router)
app.include_router(audits.router)
app.include_router(exports.router)
app.include_router(imports.router)
app.include_router(recycle.router)


@app.on_event("startup")
def startup():
    check_security_settings()
    # 启动顺序有依赖，别随手调换：
    #   1) 清遗留表
    #   2) 重建旧的 execution_results 骨架（必须在 create_all 之前，否则建不回来）
    #   3) create_all 补建缺表（test_runs / 新的 execution_results）
    #   4) 既有表的补列与回填
    #   5) 一次性把编号迁移为永久编号（含旧数据去重）
    #   6) 补删孤儿字段值 / 附件（删实体时不会自动级联，而 id 会被 SQLite 复用）
    #   7) 建作用域唯一索引（必须在迁移之后，否则历史重复编号会让建索引失败）
    drop_obsolete_asset_tables(engine)
    rebuild_legacy_execution_table(engine)
    Base.metadata.create_all(bind=engine)
    ensure_requirement_groups_schema(engine)
    ensure_project_permissions_schema(engine)
    ensure_requirement_name_alive_unique(engine)
    ensure_test_runs_platforms(engine)
    ensure_code_schema(engine)
    sweep_orphan_node_rows(engine)

    db = SessionLocal()
    try:
        ensure_global_columns(db)
        migrate_permanent_codes(db)
        ensure_groups_for_all_projects(db)
        db.commit()
    finally:
        db.close()

    ensure_code_indexes(engine)


@app.get("/health")
def health():
    return {"ok": True}

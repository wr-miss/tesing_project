"""Unified ASGI entrypoint for Cloud Run: serves frontend SPA and /api/* backend."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND_DIR = ROOT / "backend"
DIST_DIR = ROOT / "frontend" / "dist"

if BACKEND_DIR.is_dir() and str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Use writable /tmp SQLite on Cloud Run unless DATABASE_URL is explicitly configured.
if os.environ.get("K_SERVICE") and "DATABASE_URL" not in os.environ:
    os.environ["DATABASE_URL"] = "sqlite:////tmp/app.db"

# Cloud Run minimal python313 image omits OS libsqlite3.so.0; fall back to vendored pysqlite3-binary.
try:
    import sqlite3  # noqa: F401
except ImportError:
    import pysqlite3  # type: ignore
    import pysqlite3.dbapi2  # type: ignore

    sys.modules["sqlite3"] = pysqlite3
    sys.modules["sqlite3.dbapi2"] = pysqlite3.dbapi2

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.db import SessionLocal
from app.main import app as api_app
from app.models import Case, Checkpoint, NodeFieldValue, Project, Requirement, Scene
from app.services.columns import ensure_global_columns


def _seed_demo_if_empty() -> None:
    """Seed one demo project/requirement/case on fresh cloud boot so visitors see data immediately."""
    db = SessionLocal()
    try:
        if db.query(Project.id).first():
            return
        fields = {f.key: f for f in ensure_global_columns(db)}
        p = Project(name="示例项目", scene_seq=1, case_seq=1)
        db.add(p)
        db.flush()
        req = Requirement(project_id=p.id, name="登录需求")
        db.add(req)
        db.flush()
        scene = Scene(project_id=p.id, requirement_id=req.id, code="SC-0001", name="登录", sort=0)
        db.add(scene)
        db.flush()
        cp = Checkpoint(scene_id=scene.id, name="账号密码校验", sort=0)
        db.add(cp)
        db.flush()
        case = Case(project_id=p.id, checkpoint_id=cp.id, code="TC-0001", name="错误密码不可登录", sort=0)
        db.add(case)
        db.flush()
        for key, val in (
            ("precondition", "已打开登录页"),
            ("steps", "1. 输入已注册账号\n2. 输入错误密码并点击登录"),
            ("expected", "页面提示「登录名或密码错误」，停留在登录页"),
            ("priority", "P0"),
        ):
            if key in fields:
                db.add(
                    NodeFieldValue(
                        entity_type="case",
                        entity_id=case.id,
                        field_id=fields[key].id,
                        value=val,
                    )
                )
        db.commit()
    finally:
        db.close()


spa_app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@spa_app.get("/health")
def health():
    return JSONResponse({"ok": True})


if (DIST_DIR / "assets").is_dir():
    spa_app.mount("/assets", StaticFiles(directory=str(DIST_DIR / "assets")), name="assets")


@spa_app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if not DIST_DIR.is_dir():
        return JSONResponse({"detail": "frontend build missing"}, status_code=503)
    dist_root = DIST_DIR.resolve()
    if full_path:
        candidate = (dist_root / full_path).resolve()
        if candidate.is_file() and str(candidate).startswith(str(dist_root) + os.sep):
            return FileResponse(str(candidate))
    return FileResponse(str(dist_root / "index.html"))


class UnifiedASGIApp:
    """Strips /api prefix for backend API requests (matching Vite dev proxy) and serves SPA otherwise."""

    async def __call__(self, scope, receive, send):
        scope_type = scope["type"]
        if scope_type == "lifespan":
            async def wrapped_send(message):
                if message.get("type") == "lifespan.startup.complete":
                    _seed_demo_if_empty()
                await send(message)

            await api_app(scope, receive, wrapped_send)
            return

        if scope_type in ("http", "websocket"):
            path = scope.get("path", "")
            if path == "/api" or path.startswith("/api/"):
                stripped = path[4:] or "/"
                forwarded = dict(scope)
                forwarded["path"] = stripped
                forwarded["root_path"] = ""
                raw_path = scope.get("raw_path")
                if isinstance(raw_path, bytes) and raw_path.startswith(b"/api"):
                    forwarded["raw_path"] = raw_path[4:] or b"/"
                await api_app(forwarded, receive, send)
                return

        await spa_app(scope, receive, send)


app = UnifiedASGIApp()


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", "8080"))
    uvicorn.run(app, host="0.0.0.0", port=port)

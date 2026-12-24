from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import APP_VERSION, check_security_settings, settings
from app.db import SessionLocal, engine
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
from app.services.bootstrap import bootstrap_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    check_security_settings()
    bootstrap_database(engine, SessionLocal)
    yield


app = FastAPI(title="低代码测试平台", version=APP_VERSION, lifespan=lifespan)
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


@app.get("/health")
def health():
    return {"ok": True}

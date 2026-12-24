from fastapi.testclient import TestClient

from app.db import SessionLocal, engine
from app.main import app
from app.services.bootstrap import bootstrap_database


def test_lifespan_startup_health():
    with TestClient(app) as client:
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json() == {"ok": True}


def test_bootstrap_database_is_idempotent():
    bootstrap_database(engine, SessionLocal)
    bootstrap_database(engine, SessionLocal)

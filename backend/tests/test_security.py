import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["DATABASE_URL"] = "sqlite:///" + (ROOT / "data" / "test.db").as_posix()

import pytest
from fastapi.testclient import TestClient

from app import config
from app.config import check_security_settings, settings
from app.main import app
from app.services import login_limiter

client = TestClient(app)


def test_production_rejects_default_jwt_secret(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "jwt_secret", config.DEFAULT_JWT_SECRET)
    with pytest.raises(RuntimeError):
        check_security_settings()


def test_production_accepts_custom_jwt_secret(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "jwt_secret", "x" * 32)
    check_security_settings()


def test_register_can_be_disabled(monkeypatch):
    monkeypatch.setattr(settings, "allow_register", False)
    r = client.post("/auth/register", json={"login": "nobody1", "password": "secret12"})
    assert r.status_code == 403


def test_login_rate_limited(monkeypatch):
    login_limiter.clear_all()
    monkeypatch.setattr(settings, "login_max_failures", 3)
    for _ in range(3):
        assert client.post("/auth/login", json={"login": "ghost", "password": "bad"}).status_code == 401
    assert client.post("/auth/login", json={"login": "ghost", "password": "bad"}).status_code == 429
    login_limiter.clear_all()

"""Focused tests for secure one-time Initial Admin Setup token handling."""
from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

TEST_DB = BACKEND_DIR / "test_admin_setup.db"
os.environ["ENVIRONMENT"] = "development"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret-key-for-admin-setup-tests-0123456789"
os.environ.pop("INITIAL_ADMIN_USERNAME", None)
os.environ.pop("INITIAL_ADMIN_PASSWORD", None)
os.environ.pop("ADMIN_SETUP_TOKEN", None)

from app.config import get_settings  # noqa: E402
get_settings.cache_clear()

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import SecurityAuditLog, SiteSetting, User  # noqa: E402
from app.routers import auth as auth_router  # noqa: E402
from app.security import reset_rate_limit_for_tests  # noqa: E402


@pytest.fixture
def client():
    if TEST_DB.exists():
        TEST_DB.unlink()
    reset_rate_limit_for_tests()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as c:
        yield c
    if TEST_DB.exists():
        try:
            TEST_DB.unlink()
        except OSError:
            pass


def _setup_payload(token: str, username: str = "chiefadmin") -> dict:
    return {
        "setup_token": token,
        "full_name": "Chief Administrator",
        "username": username,
        "email": "chief@jnanasiri.example",
        "password": "SuperSecure#2026",
    }


def test_setup_token_security_lifecycle(client: TestClient):
    # 1. Missing token in backend env -> clear 503 error
    auth_router.settings.ADMIN_SETUP_TOKEN = None
    st = client.get("/api/auth/setup-status").json()
    assert st == {"initialized": False, "setup_token_configured": False}
    r_missing = client.post("/api/auth/admin/setup", json=_setup_payload("x" * 32))
    assert r_missing.status_code == 503
    assert "missing" in r_missing.json()["detail"].lower()

    # 2. Placeholder / weak token rejected
    auth_router.settings.ADMIN_SETUP_TOKEN = "CHANGE_ME_TOO_SHORT"
    assert client.get("/api/auth/setup-status").json()["setup_token_configured"] is False
    r_weak = client.post("/api/auth/admin/setup", json=_setup_payload("CHANGE_ME_TOO_SHORT"))
    assert r_weak.status_code == 503

    # 3. Valid strong cryptographically random token configured
    valid_token = secrets.token_urlsafe(32)
    auth_router.settings.ADMIN_SETUP_TOKEN = valid_token
    os.environ["ADMIN_SETUP_TOKEN"] = valid_token

    # setup-status MUST NEVER leak the token
    st_resp = client.get("/api/auth/setup-status")
    assert st_resp.status_code == 200
    assert st_resp.json() == {"initialized": False, "setup_token_configured": True}
    assert valid_token not in st_resp.text

    # 4. Empty or wrong token rejected + audited
    r_empty = client.post("/api/auth/admin/setup", json=_setup_payload("   "))
    assert r_empty.status_code == 400
    r_invalid = client.post("/api/auth/admin/setup", json=_setup_payload("wrong-token-" + "z" * 24))
    assert r_invalid.status_code == 403
    assert "invalid" in r_invalid.json()["detail"].lower()
    assert valid_token not in r_invalid.text

    # 5. Valid token creates EXACTLY ONE Admin account
    r_ok = client.post("/api/auth/admin/setup", json=_setup_payload(valid_token))
    assert r_ok.status_code == 201, r_ok.text
    assert valid_token not in r_ok.text

    # 6. Token is IMMEDIATELY invalidated in runtime memory AND DB
    assert auth_router.settings.ADMIN_SETUP_TOKEN is None
    assert "ADMIN_SETUP_TOKEN" not in os.environ

    st_after = client.get("/api/auth/setup-status").json()
    assert st_after == {"initialized": True, "setup_token_configured": False}

    # 7. Reusing the exact same token or trying to create a second Admin MUST fail
    r_reuse = client.post("/api/auth/admin/setup", json=_setup_payload(valid_token, username="secondadmin"))
    assert r_reuse.status_code == 403
    assert "already" in r_reuse.json()["detail"].lower()

    db = SessionLocal()
    try:
        assert db.query(User).filter(User.role == "ADMIN").count() == 1
        completed_flag = db.query(SiteSetting).filter(SiteSetting.key == "admin_setup_completed").first()
        consumed_hash = db.query(SiteSetting).filter(SiteSetting.key == "admin_setup_token_consumed_hash").first()
        assert completed_flag is not None and completed_flag.value == "true"
        assert consumed_hash is not None and consumed_hash.value != valid_token
        assert db.query(SecurityAuditLog).filter(SecurityAuditLog.event_type == "ADMIN_SETUP_INVALID_TOKEN").count() >= 1
        assert db.query(SecurityAuditLog).filter(SecurityAuditLog.event_type == "ADMIN_INITIALIZED").count() == 1
    finally:
        db.close()

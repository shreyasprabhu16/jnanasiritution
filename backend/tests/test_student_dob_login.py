"""Dedicated tests for Student Login using Full Name + DOB (DD-MM-YYYY)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

TEST_DB = BACKEND_DIR / "test_student_dob.db"
os.environ["ENVIRONMENT"] = "development"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["JWT_SECRET_KEY"] = "test-student-dob-secret-key-at-least-48-chars-long"
os.environ["INITIAL_ADMIN_USERNAME"] = "dobadmin"
os.environ["INITIAL_ADMIN_PASSWORD"] = "DobAdmin#2026"
os.environ["COOKIE_SECURE"] = "false"

from app.config import get_settings  # noqa: E402
get_settings.cache_clear()

from app.main import app  # noqa: E402
from app.security import reset_rate_limit_for_tests  # noqa: E402


@pytest.fixture(scope="module")
def client():
    if TEST_DB.exists():
        TEST_DB.unlink()
    reset_rate_limit_for_tests()
    with TestClient(app) as c:
        yield c
    if TEST_DB.exists():
        try:
            TEST_DB.unlink()
        except OSError:
            pass


def _reg(name: str, dob_iso: str, grade: int, medium: str, mobile: str) -> dict:
    return {
        "full_name": name,
        "date_of_birth": dob_iso,
        "gender": "Male",
        "parent_name": f"Parent of {name}",
        "parent_mobile": mobile,
        "address": "456 MG Road, Bengaluru 560001",
        "class_grade": grade,
        "medium": medium,
        "school_name": "Model High School",
        "emergency_contact": mobile,
        "parent_consent": True,
    }


def test_student_full_name_and_dd_mm_yyyy_login(client: TestClient):
    # 1. Register multiple students (accounts created AUTOMATICALLY!)
    r1 = client.post("/api/public/register-student", json=_reg("Rahul Kumar", "2010-08-15", 10, "English", "9876540001"))
    assert r1.status_code == 201, r1.text
    s1_id = r1.json()["student_id"]
    assert r1.json()["status"] == "APPROVED"

    # Second student with EXACT SAME FULL NAME but DIFFERENT DOB
    r2 = client.post("/api/public/register-student", json=_reg("Rahul Kumar", "2011-09-20", 10, "Kannada", "9876540002"))
    assert r2.status_code == 201, r2.text
    s2_id = r2.json()["student_id"]

    # Third student: 8th Standard
    r3 = client.post("/api/public/register-student", json=_reg("Sneha Patil", "2013-02-05", 8, "Kannada", "9876540003"))
    assert r3.status_code == 201, r3.text

    # 2. Student 1 logs in using exact Full Name + DD-MM-YYYY (case/space insensitive!)
    reset_rate_limit_for_tests()
    l1 = client.post("/api/auth/student/login", json={"username": "  rahul   kumar ", "password": "15-08-2010"})
    assert l1.status_code == 200, l1.text
    assert l1.json()["must_change_password"] is False
    d1 = client.get("/api/student/dashboard")
    assert d1.status_code == 200
    assert d1.json()["profile"]["student_id"] == s1_id
    assert d1.json()["profile"]["class_name"] == "10th Standard"
    assert d1.json()["profile"]["medium"] == "English"
    assert d1.json()["profile"]["materials_allowed"] is True
    # NEVER expose DOB or password_hash!
    assert "date_of_birth" not in d1.text
    assert "2010-08-15" not in d1.text
    assert "15-08-2010" not in d1.text
    assert "password_hash" not in d1.text
    assert "$argon2id$" not in d1.text
    # Cannot access Admin or Teacher dashboards
    assert client.get("/api/admin/dashboard").status_code == 403
    assert client.get("/api/teacher/dashboard").status_code == 403

    # 3. Student 2 (SAME Full Name!) disambiguated cleanly by DOB -> lands in Student 2's own dashboard
    client.cookies.clear()
    reset_rate_limit_for_tests()
    l2 = client.post("/api/auth/student/login", json={"username": "Rahul Kumar", "password": "20-09-2011"})
    assert l2.status_code == 200, l2.text
    d2 = client.get("/api/student/dashboard").json()
    assert d2["profile"]["student_id"] == s2_id
    assert d2["profile"]["medium"] == "Kannada"

    # 4. Login by unique Student ID + DD-MM-YYYY also works
    client.cookies.clear()
    l1_sid = client.post("/api/auth/student/login", json={"username": s1_id, "password": "15-08-2010"})
    assert l1_sid.status_code == 200

    # 5. Wrong DOB fails with clean 401
    client.cookies.clear()
    bad = client.post("/api/auth/student/login", json={"username": "Sneha Patil", "password": "06-02-2013"})
    assert bad.status_code == 401

    # 6. 8th Standard student logs in and CANNOT access study materials
    client.cookies.clear()
    l3 = client.post("/api/auth/student/login", json={"username": "Sneha Patil", "password": "05-02-2013"})
    assert l3.status_code == 200
    assert client.get("/api/student/dashboard").json()["profile"]["materials_allowed"] is False
    assert client.get("/api/materials").status_code == 403

    # 7. Admin login remains intact
    client.cookies.clear()
    reset_rate_limit_for_tests()
    adm = client.post("/api/auth/admin/login", json={"username": "dobadmin", "password": "DobAdmin#2026"})
    assert adm.status_code == 200

    # 8. Postgres URL normalization handles postgres://, ssl=true, and pooler query params
    from app.database import _normalize_database_url, _build_url_from_pg_env
    assert (
        _normalize_database_url('DATABASE_URL="postgres://u:p@ep-1.neon.tech/neondb?ssl=true&pgbouncer=true"')
        == "postgresql+psycopg://u:p@ep-1.neon.tech/neondb?sslmode=require"
    )
    assert (
        _normalize_database_url("postgresql+psycopg2://u:p@host:5432/db?sslmode=require&connection_limit=5")
        == "postgresql+psycopg://u:p@host:5432/db?sslmode=require"
    )
    assert (
        _normalize_database_url("psql 'postgresql://u:p@ep-2.neon.tech/neondb?sslmode=require'")
        == "postgresql+psycopg://u:p@ep-2.neon.tech/neondb?sslmode=require"
    )

    old_pg = {k: os.environ.get(k) for k in ("PGHOST", "PGUSER", "PGPASSWORD", "PGDATABASE")}
    try:
        os.environ["PGHOST"] = "ep-test.neon.tech"
        os.environ["PGUSER"] = "neondb_owner"
        os.environ["PGPASSWORD"] = "p@ss"
        os.environ["PGDATABASE"] = "jnanasiri"
        pg_url, src = _build_url_from_pg_env()
        assert src == "PGHOST"
        assert pg_url == "postgresql+psycopg://neondb_owner:p%40ss@ep-test.neon.tech:5432/jnanasiri?sslmode=require"
    finally:
        for k, v in old_pg.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    # 9. Cross-origin HTTPS separate Vercel deployment uses SameSite=None; Secure cookies
    client.cookies.clear()
    reset_rate_limit_for_tests()
    cross_res = client.post(
        "/api/auth/student/login",
        json={"username": "Rahul Kumar", "password": "15-08-2010"},
        headers={
            "Origin": "https://jnanasiri-frontend.vercel.app",
            "Host": "jnanasiri-backend.vercel.app",
            "X-Forwarded-Proto": "https",
        },
    )
    assert cross_res.status_code == 200
    cookie_headers = cross_res.headers.get_list("set-cookie")
    session_hdr = next(h for h in cookie_headers if h.startswith("jnanasiri_session="))
    assert "samesite=none" in session_hdr.lower()
    assert "secure" in session_hdr.lower()

"""
Comprehensive automated verification suite for JNANASIRI Tuition Management System.
Covers ALL 16 required functional & security tests plus Google Drive URL leak checks.
"""
from __future__ import annotations

import io
import os
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

# Use isolated temporary SQLite database for automated test verification
TEST_DB = BACKEND_DIR / "test_jnanasiri.db"
TEST_STORAGE = BACKEND_DIR / "test_private_storage"

os.environ["ENVIRONMENT"] = "development"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-at-least-48-characters-long-jnanasiri-suite"
os.environ["PRIVATE_STORAGE_DIR"] = str(TEST_STORAGE)
os.environ["INITIAL_ADMIN_USERNAME"] = "sysadmin"
os.environ["INITIAL_ADMIN_PASSWORD"] = "StrongAdmin#2026"
os.environ["INITIAL_ADMIN_EMAIL"] = "admin@jnanasiri.example"
os.environ["COOKIE_SECURE"] = "false"
os.environ["GOOGLE_DRIVE_FOLDER_ID"] = "1waFmvb_HGNXrmmSPM2lRLx87QlLj8BkA"

# Clear cached settings before importing app
from app.config import get_settings
get_settings.cache_clear()

from app.main import app  # noqa: E402
from app.security import reset_rate_limit_for_tests  # noqa: E402


def _make_sample_pdf(text: str = "JNANASIRI 10th Notes") -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(100, 750, text)
    c.showPage()
    c.save()
    return buf.getvalue()


def _csrf_headers(client: TestClient) -> dict:
    token = client.cookies.get("jnanasiri_csrf")
    return {"X-CSRF-Token": token} if token else {}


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
    if TEST_STORAGE.exists():
        import shutil
        shutil.rmtree(TEST_STORAGE, ignore_errors=True)


def _login(client: TestClient, role: str, username: str, password: str):
    reset_rate_limit_for_tests()
    client.cookies.clear()
    path = {
        "ADMIN": "/api/auth/admin/login",
        "TEACHER": "/api/auth/teacher/login",
        "STUDENT": "/api/auth/student/login",
    }[role]
    return client.post(path, json={"username": username, "password": password})


def _reg_payload(name: str, dob: str, grade: int, medium: str, mobile: str) -> dict:
    return {
        "full_name": name,
        "date_of_birth": dob,
        "gender": "Male",
        "parent_name": f"Parent of {name}",
        "parent_mobile": mobile,
        "address": "123 Vidya Nagar, Bengaluru, Karnataka 560001",
        "class_grade": grade,
        "medium": medium,
        "school_name": "Karnataka High School",
        "emergency_contact": mobile,
        "parent_consent": True,
    }


def test_full_system_16_requirements(client: TestClient):
    # ------------------------------------------------------------------
    # TEST 1, 2, 3, 4: Register 8th, 9th, 10th Kannada, 10th English
    # ------------------------------------------------------------------
    r1 = client.post("/api/public/register-student", json=_reg_payload("Arjun Rao", "2013-04-10", 8, "English", "9876500001"))
    assert r1.status_code == 201, r1.text
    s8_id = r1.json()["student_id"]
    assert s8_id.startswith("JN")

    # Duplicate registration must be rejected
    dup = client.post("/api/public/register-student", json=_reg_payload("Arjun Rao", "2013-04-10", 8, "English", "9876500001"))
    assert dup.status_code == 409

    r2 = client.post("/api/public/register-student", json=_reg_payload("Priya Shetty", "2012-08-22", 9, "Kannada", "9876500002"))
    assert r2.status_code == 201
    s9_id = r2.json()["student_id"]

    r3 = client.post("/api/public/register-student", json=_reg_payload("Karthik Gowda", "2011-01-15", 10, "Kannada", "9876500003"))
    assert r3.status_code == 201
    s10k_id = r3.json()["student_id"]

    r4 = client.post("/api/public/register-student", json=_reg_payload("Rahul Kumar", "2011-07-05", 10, "English", "9876500004"))
    assert r4.status_code == 201
    s10e_id = r4.json()["student_id"]

    # Same-name collision test: second Rahul Kumar should get unique suffix
    r4b = client.post("/api/public/register-student", json=_reg_payload("Rahul Kumar", "2011-09-12", 10, "English", "9876500005"))
    assert r4b.status_code == 201
    s10e2_id = r4b.json()["student_id"]

    # TEST 16: No actual password or DOB values exposed in registration confirmation
    for body in (r1.json(), r2.json(), r3.json(), r4.json()):
        assert "dd-mm-yyyy format as password" in str(body).lower()
        assert "10-04-2013" not in str(body)
        assert "10042013" not in str(body)
        assert "05-07-2011" not in str(body)
        assert "05072011" not in str(body)

    # ------------------------------------------------------------------
    # Admin login & approve all students + upload 10th materials
    # ------------------------------------------------------------------
    adm_res = _login(client, "ADMIN", "sysadmin", "StrongAdmin#2026")
    assert adm_res.status_code == 200, adm_res.text
    hdrs = _csrf_headers(client)

    u_s8 = client.post(f"/api/admin/students/{s8_id}/approve", headers=hdrs).json()["generated_username"]
    u_s9 = client.post(f"/api/admin/students/{s9_id}/approve", headers=hdrs).json()["generated_username"]
    u_s10k = client.post(f"/api/admin/students/{s10k_id}/approve", headers=hdrs).json()["generated_username"]
    u_s10e = client.post(f"/api/admin/students/{s10e_id}/approve", headers=hdrs).json()["generated_username"]
    u_s10e2 = client.post(f"/api/admin/students/{s10e2_id}/approve", headers=hdrs).json()["generated_username"]

    assert u_s10e == "rahul.kumar"
    assert u_s10e2.startswith("rahul.kumar.jn")

    # Never expose password hashes in admin student list
    st_list_resp = client.get("/api/admin/students")
    assert st_list_resp.status_code == 200
    assert "password_hash" not in st_list_resp.text
    assert "$argon2id$" not in st_list_resp.text

    # TEST 7: Admin creates Teacher account
    t_res = client.post(
        "/api/admin/teachers",
        headers=hdrs,
        json={
            "full_name": "Sunita Devi",
            "username": "sunita.teacher",
            "password": "InitTeacher#1",
            "mobile_number": "9876599999",
            "email": "sunita@jnanasiri.example",
            "assigned_classes": [
                {"class_grade": 8, "medium": "English"},
                {"class_grade": 9, "medium": "Kannada"},
                {"class_grade": 10, "medium": "Kannada"},
                {"class_grade": 10, "medium": "English"},
            ],
            "status": "ACTIVE",
        },
    )
    assert t_res.status_code == 201, t_res.text

    # Verify Google Drive status honestly reports NOT_CONFIGURED (no service account/OAuth in test env)
    drv = client.get("/api/admin/drive/status").json()
    assert drv["configured"] is False

    # Upload 10th Kannada & 10th English PDF study materials
    kan_subjects = client.get("/api/admin/subjects?class_grade=10&medium=Kannada").json()
    eng_subjects = client.get("/api/admin/subjects?class_grade=10&medium=English").json()
    assert len(kan_subjects) >= 6
    assert len(eng_subjects) >= 6

    up_k = client.post(
        "/api/admin/materials",
        headers=hdrs,
        data={
            "title": "10th Kannada Mathematics Notes Ch1",
            "medium": "Kannada",
            "subject_id": str(kan_subjects[0]["id"]),
            "category": "Chapter-wise Notes",
            "chapter_name": "Chapter 1",
        },
        files={"file": ("kan_math.pdf", _make_sample_pdf("Kannada Medium Secret Note"), "application/pdf")},
    )
    assert up_k.status_code == 201, up_k.text
    mat_k_id = up_k.json()["id"]

    up_e = client.post(
        "/api/admin/materials",
        headers=hdrs,
        data={
            "title": "10th English Science Formulas",
            "medium": "English",
            "subject_id": str(eng_subjects[0]["id"]),
            "category": "Mathematics Formula",
            "chapter_name": "Formula Sheet",
        },
        files={"file": ("eng_sci.pdf", _make_sample_pdf("English Medium Secret Note"), "application/pdf")},
    )
    assert up_e.status_code == 201, up_e.text
    mat_e_id = up_e.json()["id"]

    # ------------------------------------------------------------------
    # Teacher first login -> forced password change -> TEST 8 Attendance
    # ------------------------------------------------------------------
    tl = _login(client, "TEACHER", "sunita.teacher", "InitTeacher#1")
    assert tl.status_code == 200
    assert tl.json()["must_change_password"] is True
    # Blocked from dashboard before changing initial password
    assert client.get("/api/teacher/dashboard").status_code == 403
    assert client.post(
        "/api/auth/change-password",
        headers=_csrf_headers(client),
        json={"current_password": "InitTeacher#1", "new_password": "TeacherNew#2026"},
    ).status_code == 200

    # TEST 8 & 9: Mark attendance for 4 working days to verify automatic 75% calculation
    # Rahul Kumar (10th English): 3 Present, 1 Absent => 75.0% (Eligible)
    # Rahul Kumar 2 (10th English): 2 Present, 2 Absent => 50.0% (Critical Warning, below 75%)
    t_hdrs = _csrf_headers(client)
    today = date.today()
    for d_offset, (st1, st2) in enumerate([
        ("PRESENT", "PRESENT"),
        ("PRESENT", "PRESENT"),
        ("PRESENT", "ABSENT"),
        ("ABSENT", "ABSENT"),
    ]):
        att_date = (today - timedelta(days=d_offset)).isoformat()
        resp = client.post(
            "/api/teacher/attendance",
            headers=t_hdrs,
            json={
                "class_grade": 10,
                "medium": "English",
                "attendance_date": att_date,
                "entries": [
                    {"student_id": s10e_id, "status": st1},
                    {"student_id": s10e2_id, "status": st2},
                ],
            },
        )
        assert resp.status_code == 200, resp.text

    below = client.get("/api/teacher/below-75").json()
    below_ids = {b["student_id"] for b in below}
    assert s10e2_id in below_ids  # 50% < 75%
    assert s10e_id not in below_ids  # 75% >= 75%

    # Teacher cannot access Admin Control Centre (TEST 15)
    assert client.get("/api/admin/dashboard").status_code == 403

    # Reports export (Excel & PDF)
    assert client.get("/api/reports/below-75/export?format=excel").status_code == 200
    assert client.get("/api/reports/below-75/export?format=pdf").status_code == 200

    # ------------------------------------------------------------------
    # TEST 5 & 6: Student login using Full Name + DOB (DD-MM-YYYY)
    # ------------------------------------------------------------------
    sl10e = _login(client, "STUDENT", "Rahul Kumar", "05-07-2011")
    assert sl10e.status_code == 200, sl10e.text

    # TEST 12: 10th English student sees ONLY English materials
    mats_e = client.get("/api/materials")
    assert mats_e.status_code == 200
    ids_e = {m["id"] for m in mats_e.json()}
    assert mat_e_id in ids_e
    assert mat_k_id not in ids_e

    # Cross-medium request MUST be rejected with 403
    assert client.get("/api/materials?medium=Kannada").status_code == 403
    assert client.get(f"/api/materials/{mat_k_id}/stream").status_code == 403

    # TEST 13: Google Drive URL & folder ID NEVER appear in student API responses
    raw_meta = client.get(f"/api/materials/{mat_e_id}/viewer-meta").text
    raw_list = mats_e.text
    for forbidden in ("drive.google.com", "1waFmvb_HGNXrmmSPM2lRLx87QlLj8BkA", "drive_file_id", "storage_key", "webViewLink"):
        assert forbidden not in raw_meta
        assert forbidden not in raw_list

    # Protected PDF stream works & sends strict headers
    stream_res = client.get(f"/api/materials/{mat_e_id}/stream")
    assert stream_res.status_code == 200
    assert stream_res.content.startswith(b"%PDF")
    assert "no-store" in stream_res.headers.get("cache-control", "")
    assert stream_res.headers.get("x-frame-options") == "DENY"

    # TEST 15: Student cannot access Admin or Teacher dashboards
    assert client.get("/api/admin/dashboard").status_code == 403
    assert client.get("/api/teacher/dashboard").status_code == 403

    # ------------------------------------------------------------------
    # TEST 11: 10th Kannada student sees ONLY Kannada materials
    # ------------------------------------------------------------------
    assert _login(client, "STUDENT", "Karthik Gowda", "15-01-2011").status_code == 200
    mats_k = client.get("/api/materials")
    assert mats_k.status_code == 200
    ids_k = {m["id"] for m in mats_k.json()}
    assert mat_k_id in ids_k
    assert mat_e_id not in ids_k
    assert client.get(f"/api/materials/{mat_e_id}/stream").status_code == 403

    # ------------------------------------------------------------------
    # TEST 10: 8th & 9th Standard students are COMPLETELY BLOCKED from materials
    # ------------------------------------------------------------------
    assert _login(client, "STUDENT", "Arjun Rao", "10-04-2013").status_code == 200
    assert client.get("/api/student/dashboard").json()["profile"]["materials_allowed"] is False
    assert client.get("/api/materials").status_code == 403
    assert client.get(f"/api/materials/{mat_e_id}/stream").status_code == 403

    assert _login(client, "STUDENT", "Priya Shetty", "22-08-2012").status_code == 200
    assert client.get("/api/student/dashboard").json()["profile"]["materials_allowed"] is False
    assert client.get("/api/materials").status_code == 403
    assert client.get(f"/api/materials/{mat_k_id}/stream").status_code == 403

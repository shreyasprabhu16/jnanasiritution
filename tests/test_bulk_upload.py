"""Comprehensive tests for JNANASIRI Bulk Study Material PDF Upload System."""
from __future__ import annotations

import io
import json
import os
import shutil
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

TEST_DB = BACKEND_DIR / "test_bulk_upload.db"
TEST_STORAGE = BACKEND_DIR / "test_bulk_storage"

os.environ["ENVIRONMENT"] = "development"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["JWT_SECRET_KEY"] = "test-bulk-upload-secret-key-at-least-48-chars-long"
os.environ["PRIVATE_STORAGE_DIR"] = str(TEST_STORAGE)
os.environ["INITIAL_ADMIN_USERNAME"] = "bulkadmin"
os.environ["INITIAL_ADMIN_PASSWORD"] = "BulkAdmin#2026"
os.environ["COOKIE_SECURE"] = "false"
os.environ.pop("GOOGLE_SERVICE_ACCOUNT_FILE", None)
os.environ.pop("GOOGLE_SERVICE_ACCOUNT_JSON_B64", None)
os.environ.pop("GOOGLE_OAUTH_REFRESH_TOKEN", None)

from app.config import get_settings  # noqa: E402
get_settings.cache_clear()

from app.main import app  # noqa: E402
from app.security import reset_rate_limit_for_tests  # noqa: E402


def _make_pdf(text: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(80, 750, text)
    c.showPage()
    c.save()
    return buf.getvalue()


def _csrf(client: TestClient) -> dict:
    tok = client.cookies.get("jnanasiri_csrf")
    return {"X-CSRF-Token": tok} if tok else {}


@pytest.fixture(scope="module")
def client():
    if TEST_DB.exists():
        TEST_DB.unlink()
    if TEST_STORAGE.exists():
        shutil.rmtree(TEST_STORAGE, ignore_errors=True)
    reset_rate_limit_for_tests()
    with TestClient(app) as c:
        yield c
    if TEST_DB.exists():
        try:
            TEST_DB.unlink()
        except OSError:
            pass
    if TEST_STORAGE.exists():
        shutil.rmtree(TEST_STORAGE, ignore_errors=True)


def test_bulk_upload_5_subjects_security_and_isolation(client: TestClient):
    # Admin login
    r = client.post("/api/auth/admin/login", json={"username": "bulkadmin", "password": "BulkAdmin#2026"})
    assert r.status_code == 200
    hdrs = _csrf(client)

    # Check upload config
    cfg = client.get("/api/materials/upload-config").json()
    assert cfg["class_grade"] == 10
    assert cfg["max_bulk_files"] >= 5
    eng_map = {s["name"]: s["id"] for s in cfg["subjects"] if s["medium"] == "English"}
    kan_map = {s["name"]: s["id"] for s in cfg["subjects"] if s["medium"] == "Kannada"}

    # 1. Upload 5 English Medium subject PDFs simultaneously with distinct subjects
    five_subjects = [
        ("Kannada_Chapter_1.pdf", "Kannada"),
        ("English_Chapter_1.pdf", "English"),
        ("Mathematics_Chapter_1.pdf", "Mathematics"),
        ("Science_Chapter_1.pdf", "Science"),
        ("Social_Science_Chapter_1.pdf", "Social Science"),
    ]
    files = [
        ("files", (fname, _make_pdf(f"English Medium {subj} Chapter 1"), "application/pdf"))
        for fname, subj in five_subjects
    ]
    meta = [
        {
            "title": f"10th EN {subj} Ch 1",
            "medium": "English",
            "subject_id": eng_map[subj],
            "category": "Chapter-wise Notes",
            "chapter_name": "Chapter 1",
        }
        for _, subj in five_subjects
    ]
    up_en = client.post(
        "/api/materials/bulk-upload",
        headers=hdrs,
        files=files,
        data={"metadata_json": json.dumps(meta)},
    )
    assert up_en.status_code == 201, up_en.text
    body_en = up_en.json()
    assert body_en["total"] == 5
    assert body_en["succeeded"] == 5
    assert body_en["failed"] == 0
    assert body_en["duplicates"] == 0

    for item in body_en["results"]:
        assert item["status"] == "SUCCESS"
        assert "JNANASIRI STUDY MATERIALS/10TH STANDARD/ENGLISH MEDIUM/" in item["folder_path"]

    # 2. Duplicate upload MUST be prevented
    dup_resp = client.post(
        "/api/materials/bulk-upload",
        headers=hdrs,
        files=[files[0]],
        data={"metadata_json": json.dumps([meta[0]])},
    )
    assert dup_resp.status_code == 201
    assert dup_resp.json()["duplicates"] == 1
    assert dup_resp.json()["results"][0]["status"] == "DUPLICATE"

    # 3. Upload Kannada Medium materials
    kan_files = [
        ("files", ("KN_Mathematics_Formula.pdf", _make_pdf("Kannada Maths Formulas"), "application/pdf")),
        ("files", ("KN_Science_Notes.pdf", _make_pdf("Kannada Science Notes"), "application/pdf")),
    ]
    kan_meta = [
        {"title": "10th KN Maths Formula", "medium": "Kannada", "subject_id": kan_map["Mathematics"], "category": "Mathematics Formula"},
        {"title": "10th KN Science Notes", "medium": "Kannada", "subject_id": kan_map["Science"], "category": "Chapter-wise Notes"},
    ]
    up_kn = client.post(
        "/api/materials/bulk-upload",
        headers=hdrs,
        files=kan_files,
        data={"metadata_json": json.dumps(kan_meta)},
    )
    assert up_kn.status_code == 201
    assert up_kn.json()["succeeded"] == 2
    assert "KANNADA MEDIUM/Mathematics" in up_kn.json()["results"][0]["folder_path"]

    # 3b. Regression test: benign PDF with '/JS' inside a compressed/text stream MUST succeed (no false positive!)
    benign_stream_pdf = _make_pdf("Question 1: Evaluate /JS and /A /B ratios in Hindi MQP")
    up_benign = client.post(
        "/api/materials/bulk-upload",
        headers=hdrs,
        files=[("files", ("2026-27 SSLC Hindi key answer MQP 4.pdf", benign_stream_pdf, "application/pdf"))],
        data={"metadata_json": json.dumps([{"title": "2026-27 SSLC Hindi key answer MQP 4", "medium": "English", "subject_id": eng_map["Hindi"], "category": "Model Question Papers"}])},
    )
    assert up_benign.status_code == 201, up_benign.text
    assert up_benign.json()["succeeded"] == 1

    # 4. Security validation: reject non-PDF, fake PDF bytes, and risky JS PDF
    js_pdf = _make_pdf("Evil payload") + b"\n/JavaScript (app.alert(1))\n"
    bad_files = [
        ("files", ("notes.txt", b"not a pdf", "text/plain")),
        ("files", ("fake.pdf", b"NOT_A_REAL_PDF_FILE", "application/pdf")),
        ("files", ("risky.pdf", js_pdf, "application/pdf")),
    ]
    bad_meta = [
        {"title": "Bad txt", "medium": "English", "subject_id": eng_map["English"]},
        {"title": "Fake pdf", "medium": "English", "subject_id": eng_map["English"]},
        {"title": "Risky pdf", "medium": "English", "subject_id": eng_map["English"]},
    ]
    up_bad = client.post(
        "/api/materials/bulk-upload",
        headers=hdrs,
        files=bad_files,
        data={"metadata_json": json.dumps(bad_meta)},
    )
    assert up_bad.status_code == 201
    assert up_bad.json()["succeeded"] == 0
    assert up_bad.json()["failed"] == 3

    # 5. Folder tree & upload history reflect all uploads accurately
    tree = client.get("/api/materials/folder-tree").json()
    assert tree["root"] == "JNANASIRI STUDY MATERIALS"
    assert tree["class_folder"] == "10TH STANDARD"
    med_totals = {m["medium"]: m["total_materials"] for m in tree["mediums"]}
    assert med_totals["English"] == 6
    assert med_totals["Kannada"] == 2

    hist = client.get("/api/materials/upload-history").json()
    statuses = [h["upload_status"] for h in hist]
    assert "SUCCESS" in statuses
    assert "DUPLICATE" in statuses
    assert "FAILED" in statuses

    # 6. Register & approve 10th English, 10th Kannada, and 9th student to verify strict access
    for name, dob, grade, med, mob in [
        ("Ananya EN", "2011-03-10", 10, "English", "9876511111"),
        ("Kiran KN", "2011-04-11", 10, "Kannada", "9876522222"),
        ("Rohan Nine", "2012-05-12", 9, "English", "9876533333"),
    ]:
        rr = client.post(
            "/api/public/register-student",
            json={
                "full_name": name,
                "date_of_birth": dob,
                "gender": "Female" if "Ananya" in name else "Male",
                "parent_name": "Guardian",
                "parent_mobile": mob,
                "address": "Bengaluru Karnataka 560001",
                "class_grade": grade,
                "medium": med,
                "school_name": "Govt High School",
                "emergency_contact": mob,
                "parent_consent": True,
            },
        )
        sid = rr.json()["student_id"]
        client.post(f"/api/admin/students/{sid}/approve", headers=hdrs)

    # 10th English student: sees ONLY 5 English materials, cannot upload, ZERO Drive URL leakage
    client.cookies.clear()
    client.post("/api/auth/student/login", json={"username": "Ananya EN", "password": "10-03-2011"})
    m_en = client.get("/api/materials")
    assert m_en.status_code == 200
    assert len(m_en.json()) == 6
    assert "drive.google.com" not in m_en.text
    assert "1waFmvb_HGNXrmmSPM2lRLx87QlLj8BkA" not in m_en.text
    # Protected stream works
    first_id = m_en.json()[0]["id"]
    stream = client.get(f"/api/materials/{first_id}/stream")
    assert stream.status_code == 200 and stream.content.startswith(b"%PDF")
    # Students CANNOT upload
    assert client.post("/api/materials/bulk-upload", headers=_csrf(client), files=[files[0]], data={"metadata_json": json.dumps([meta[0]])}).status_code == 403

    # 10th Kannada student: sees ONLY 2 Kannada materials
    client.cookies.clear()
    client.post("/api/auth/student/login", json={"username": "Kiran KN", "password": "11-04-2011"})
    m_kn = client.get("/api/materials")
    assert m_kn.status_code == 200
    assert len(m_kn.json()) == 2

    # 9th student: COMPLETELY BLOCKED
    client.cookies.clear()
    client.post("/api/auth/student/login", json={"username": "Rohan Nine", "password": "12-05-2012"})
    assert client.get("/api/materials").status_code == 403

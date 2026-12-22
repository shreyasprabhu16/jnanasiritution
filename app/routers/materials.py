from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import (
    AcademicYear,
    ClassRoom,
    MaterialAccessLog,
    MaterialUploadHistory,
    Student,
    StudyMaterial,
    Subject,
    User,
)
from app.schemas import StudentMaterialOut
from app.security import check_role_permission, get_client_ip, get_current_user, log_security_event, require_roles, verify_csrf
from app.services.drive_service import drive_service
from app.services.storage_service import (
    build_material_folder_parts,
    build_material_folder_path,
    read_private_file,
    sanitize_filename,
    save_private_pdf,
    validate_and_scan_pdf,
)

router = APIRouter(prefix="/api/materials", tags=["Study Materials (Protected)"])
settings = get_settings()

MATERIAL_CATEGORIES = [
    "Chapter-wise Notes",
    "Mathematics Formula",
    "Model Question Papers",
    "Previous Year Question Papers",
]


def _log_access(
    db: Session,
    request: Request,
    user: User,
    action: str,
    *,
    material_id: int | None = None,
    student_code: str | None = None,
    details: str | None = None,
) -> None:
    db.add(
        MaterialAccessLog(
            material_id=material_id,
            user_id=user.id,
            student_code=student_code,
            action=action,
            ip_address=get_client_ip(request),
            user_agent=(request.headers.get("user-agent") or "")[:255],
            details=details,
        )
    )
    db.commit()


def _verify_student_material_access(
    db: Session,
    request: Request,
    user: User,
    requested_medium: Optional[str] = None,
) -> Student:
    student = db.query(Student).filter(Student.user_id == user.id).first()
    if not student or student.status != "APPROVED":
        _log_access(db, request, user, "DENIED_DISABLED", details="Student not approved or disabled")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your student account is not authorized to view study materials.",
        )

    cls = db.query(ClassRoom).filter(ClassRoom.id == student.class_id).first()
    # HARD BACKEND ENFORCEMENT: Study Materials are ONLY for 10th Standard!
    if not cls or cls.grade_level != 10 or not cls.materials_enabled:
        _log_access(
            db,
            request,
            user,
            "DENIED_CLASS",
            student_code=student.student_id,
            details=f"Attempted access from {cls.name if cls else 'unknown'} (only 10th Standard allowed).",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Study Materials are available exclusively for 10th Standard students.",
        )

    # HARD BACKEND ENFORCEMENT: Medium isolation (Kannada student -> Kannada only; English -> English only)
    if requested_medium and requested_medium != student.medium:
        _log_access(
            db,
            request,
            user,
            "DENIED_MEDIUM",
            student_code=student.student_id,
            details=f"Attempted {requested_medium} medium while enrolled in {student.medium}.",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. You are authorized only for {student.medium} Medium materials.",
        )

    return student


def _serialize_safe_material(m: StudyMaterial, subject_name: str) -> dict:
    """
    Strictly strips ALL storage/Drive metadata.
    Never returns drive_file_id, storage_key, drive_url, webViewLink, or folder ID!
    """
    return {
        "id": m.public_id,
        "title": m.title,
        "description": m.description,
        "medium": m.medium,
        "subject_id": m.subject_id,
        "subject_name": subject_name,
        "category": m.category,
        "chapter_name": m.chapter_name,
        "mime_type": m.mime_type,
        "page_count": m.page_count,
        "created_at": m.created_at,
    }


# ---------------------------------------------------------------------------
# Bulk Upload Configuration, History, Folder Tree & Upload Endpoint
# (ADMIN & authorized TEACHER only — ZERO Drive URLs or credentials exposed!)
# ---------------------------------------------------------------------------
@router.get("/upload-config")
def get_bulk_upload_config(
    user: User = Depends(require_roles("ADMIN", "TEACHER")),
    db: Session = Depends(get_db),
):
    cls_10 = db.query(ClassRoom).filter(ClassRoom.grade_level == 10).first()
    subjects = []
    if cls_10:
        rows = (
            db.query(Subject)
            .filter(Subject.class_id == cls_10.id, Subject.is_active.is_(True))
            .order_by(Subject.medium, Subject.name)
            .all()
        )
        subjects = [{"id": s.id, "name": s.name, "code": s.code, "medium": s.medium} for s in rows]

    years = (
        db.query(AcademicYear)
        .filter(AcademicYear.is_active.is_(True))
        .order_by(AcademicYear.is_current.desc(), AcademicYear.name.desc())
        .all()
    )

    return {
        "class_grade": 10,
        "class_name": "10th Standard",
        "max_file_size_mb": settings.MAX_MATERIAL_FILE_SIZE_MB,
        "max_bulk_files": settings.MAX_BULK_UPLOAD_FILES,
        "accepted_extensions": [".pdf"],
        "drive_configured": settings.drive_is_configured,
        "storage_mode": "GOOGLE_DRIVE" if settings.drive_is_configured else "LOCAL_PRIVATE",
        "subjects": subjects,
        "academic_years": [{"id": y.id, "name": y.name, "is_current": y.is_current} for y in years],
        "categories": MATERIAL_CATEGORIES,
    }


@router.get("/upload-history")
def get_upload_history(
    limit: int = Query(50, ge=1, le=200),
    user: User = Depends(require_roles("ADMIN", "TEACHER")),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(MaterialUploadHistory)
        .order_by(MaterialUploadHistory.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": r.id,
            "batch_id": r.batch_id,
            "original_filename": r.original_filename,
            "title": r.title,
            "medium": r.medium,
            "subject_name": r.subject_name,
            "category": r.category,
            "academic_year": r.academic_year,
            "file_size_bytes": r.file_size_bytes,
            "storage_destination": r.storage_destination,
            "folder_path": r.folder_path,
            "upload_status": r.upload_status,
            "error_message": r.error_message,
            "uploaded_by_name": r.uploaded_by_name,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/folder-tree")
def get_material_folder_tree(
    user: User = Depends(require_roles("ADMIN", "TEACHER")),
    db: Session = Depends(get_db),
):
    cls_10 = db.query(ClassRoom).filter(ClassRoom.grade_level == 10).first()
    if not cls_10:
        return {"root": "JNANASIRI STUDY MATERIALS", "mediums": []}

    tree = []
    for med in ("Kannada", "English"):
        subjects = (
            db.query(Subject)
            .filter(Subject.class_id == cls_10.id, Subject.medium == med, Subject.is_active.is_(True))
            .order_by(Subject.name)
            .all()
        )
        subj_nodes = []
        med_total = 0
        for s in subjects:
            count = (
                db.query(StudyMaterial)
                .filter(
                    StudyMaterial.class_id == cls_10.id,
                    StudyMaterial.medium == med,
                    StudyMaterial.subject_id == s.id,
                    StudyMaterial.status == "ACTIVE",
                )
                .count()
            )
            med_total += count
            subj_nodes.append({
                "subject_id": s.id,
                "subject_name": s.name,
                "folder_name": s.name,
                "material_count": count,
            })
        tree.append({
            "medium": med,
            "folder_name": f"{med.upper()} MEDIUM",
            "total_materials": med_total,
            "subjects": subj_nodes,
        })

    return {
        "root": "JNANASIRI STUDY MATERIALS",
        "class_folder": "10TH STANDARD",
        "mediums": tree,
    }


@router.post("/bulk-upload", status_code=201)
async def bulk_upload_materials(
    request: Request,
    files: list[UploadFile] = File(...),
    metadata_json: str = Form(...),
    batch_id: Optional[str] = Form(None),
    user: User = Depends(require_roles("ADMIN", "TEACHER")),
    db: Session = Depends(get_db),
):
    """
    Uploads one or multiple 10th Standard PDF study materials in a single request.
    - Supports per-file subject, medium, title, category, chapter_name, description, academic_year_id.
    - Validates extension, MIME type, size limit, %PDF- magic bytes, structure, and risky PDF actions.
    - Prevents duplicate uploads (SHA-256 content hash per medium + subject + academic year).
    - Automatically organizes into JNANASIRI STUDY MATERIALS / 10TH STANDARD / <MEDIUM> MEDIUM / <Subject>.
    - Uploads to Google Drive when configured; otherwise stores in organized private backend storage.
    - Records full upload history and access logs; returns per-file success/failure results.
    """
    verify_csrf(request)
    if user.role == "TEACHER" and not check_role_permission(db, "TEACHER", "upload_materials"):
        raise HTTPException(status_code=403, detail="Uploading materials is currently disabled by Admin.")

    if not files:
        raise HTTPException(status_code=400, detail="Please select at least one PDF file to upload.")
    if len(files) > settings.MAX_BULK_UPLOAD_FILES:
        raise HTTPException(
            status_code=400,
            detail=f"You can upload at most {settings.MAX_BULK_UPLOAD_FILES} PDF files per batch.",
        )

    try:
        meta_list = json.loads(metadata_json)
        if not isinstance(meta_list, list):
            raise ValueError("metadata_json must be a JSON array.")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid metadata_json payload.")

    if len(meta_list) != len(files):
        raise HTTPException(
            status_code=400,
            detail="Metadata count does not match the number of uploaded files.",
        )

    cls_10 = db.query(ClassRoom).filter(ClassRoom.grade_level == 10).first()
    if not cls_10:
        raise HTTPException(status_code=400, detail="10th Standard class is not configured.")

    default_year = db.query(AcademicYear).filter(AcademicYear.is_current.is_(True)).first()
    resolved_batch_id = (batch_id or str(uuid.uuid4()))[:36]
    ip = get_client_ip(request)

    results = []
    succeeded = 0
    failed = 0
    duplicates = 0

    for idx, upload_file in enumerate(files):
        meta = meta_list[idx] if isinstance(meta_list[idx], dict) else {}
        raw_filename = upload_file.filename or f"file_{idx + 1}.pdf"
        safe_name = sanitize_filename(raw_filename)
        title = (meta.get("title") or safe_name.rsplit(".", 1)[0]).strip()[:220]
        medium = (meta.get("medium") or "English").strip()
        subject_id = meta.get("subject_id")
        category = (meta.get("category") or "Chapter-wise Notes").strip()
        chapter_name = (meta.get("chapter_name") or "").strip() or None
        description = (meta.get("description") or "").strip() or None
        academic_year_id = meta.get("academic_year_id") or (default_year.id if default_year else None)
        is_published = bool(meta.get("is_published", True))

        if category not in MATERIAL_CATEGORIES:
            category = "Chapter-wise Notes"

        subject_name_for_log = "Unknown"
        folder_path = None
        year_row = (
            db.query(AcademicYear).filter(AcademicYear.id == int(academic_year_id)).first()
            if academic_year_id
            else default_year
        )
        year_label = year_row.name if year_row else None

        try:
            if medium not in ("Kannada", "English"):
                raise HTTPException(status_code=400, detail="Medium must be Kannada or English.")

            if subject_id is None:
                raise HTTPException(status_code=400, detail="Please assign a subject to this PDF.")
            subject = (
                db.query(Subject)
                .filter(
                    Subject.id == int(subject_id),
                    Subject.class_id == cls_10.id,
                    Subject.medium == medium,
                )
                .first()
            )
            if not subject:
                raise HTTPException(
                    status_code=400,
                    detail=f"Assigned subject does not belong to 10th Standard {medium} Medium.",
                )
            subject_name_for_log = subject.name
            folder_parts = build_material_folder_parts(medium, subject.name)
            folder_path = build_material_folder_path(medium, subject.name)

            # Read and strictly validate + scan PDF content
            data = await upload_file.read()
            clean_name, size_bytes, page_count, sha256_hex = validate_and_scan_pdf(
                data,
                filename=raw_filename,
                mime_type=upload_file.content_type,
            )

            # Duplicate prevention by content hash in same medium + subject + academic year
            dup_q = db.query(StudyMaterial.id).filter(
                StudyMaterial.class_id == cls_10.id,
                StudyMaterial.medium == medium,
                StudyMaterial.subject_id == subject.id,
                StudyMaterial.file_sha256 == sha256_hex,
                StudyMaterial.status == "ACTIVE",
            )
            if year_row:
                dup_q = dup_q.filter(StudyMaterial.academic_year_id == year_row.id)
            if dup_q.first():
                duplicates += 1
                db.add(
                    MaterialUploadHistory(
                        batch_id=resolved_batch_id,
                        original_filename=clean_name,
                        title=title,
                        medium=medium,
                        subject_name=subject.name,
                        category=category,
                        academic_year=year_label,
                        file_size_bytes=size_bytes,
                        storage_destination="NONE",
                        folder_path=folder_path,
                        upload_status="DUPLICATE",
                        error_message="Duplicate PDF detected (identical file already uploaded for this subject and medium).",
                        uploaded_by_id=user.id,
                        uploaded_by_name=user.full_name,
                    )
                )
                results.append({
                    "filename": raw_filename,
                    "title": title,
                    "subject_name": subject.name,
                    "medium": medium,
                    "status": "DUPLICATE",
                    "error": "Duplicate PDF: this exact file is already uploaded for the selected subject and medium.",
                })
                continue

            # Upload destination: Google Drive (when configured) else organized private storage
            storage_key = None
            drive_file_id = None
            source_type = "LOCAL"
            note = None

            if settings.drive_is_configured:
                try:
                    drive_file_id = drive_service.upload_pdf_bytes(data, clean_name, folder_parts)
                    source_type = "GOOGLE_DRIVE"
                except Exception as exc:
                    # Explicit fallback warning (never pretends it succeeded on Drive)
                    storage_key, _, _ = save_private_pdf(
                        data,
                        mime_type="application/pdf",
                        filename=raw_filename,
                        medium=medium,
                        subject_name=subject.name,
                    )
                    source_type = "LOCAL"
                    note = f"Google Drive upload failed ({type(exc).__name__}); stored securely in private server storage instead."
            else:
                storage_key, _, _ = save_private_pdf(
                    data,
                    mime_type="application/pdf",
                    filename=raw_filename,
                    medium=medium,
                    subject_name=subject.name,
                )

            mat = StudyMaterial(
                title=title,
                description=description,
                class_id=cls_10.id,
                medium=medium,
                subject_id=subject.id,
                academic_year_id=year_row.id if year_row else None,
                category=category,
                chapter_name=chapter_name,
                original_filename=clean_name,
                file_sha256=sha256_hex,
                folder_path=folder_path,
                status="ACTIVE",
                source_type=source_type,
                storage_key=storage_key,
                drive_file_id=drive_file_id,
                mime_type="application/pdf",
                file_size_bytes=size_bytes,
                page_count=page_count,
                is_published=is_published,
                uploaded_by_id=user.id,
            )
            db.add(mat)
            db.flush()

            db.add(
                MaterialUploadHistory(
                    batch_id=resolved_batch_id,
                    material_id=mat.id,
                    original_filename=clean_name,
                    title=title,
                    medium=medium,
                    subject_name=subject.name,
                    category=category,
                    academic_year=year_label,
                    file_size_bytes=size_bytes,
                    storage_destination=source_type,
                    folder_path=folder_path,
                    upload_status="SUCCESS",
                    error_message=note,
                    uploaded_by_id=user.id,
                    uploaded_by_name=user.full_name,
                )
            )
            db.add(
                MaterialAccessLog(
                    material_id=mat.id,
                    user_id=user.id,
                    action="UPLOAD",
                    ip_address=ip,
                    details=f"Bulk uploaded '{title}' ({medium} / {subject.name}) to {source_type}",
                )
            )
            succeeded += 1
            results.append({
                "id": mat.public_id,
                "filename": clean_name,
                "title": title,
                "subject_name": subject.name,
                "medium": medium,
                "category": category,
                "folder_path": folder_path,
                "file_size_bytes": size_bytes,
                "page_count": page_count,
                "storage_destination": source_type,
                "status": "SUCCESS",
                "note": note,
            })

        except HTTPException as http_exc:
            failed += 1
            db.add(
                MaterialUploadHistory(
                    batch_id=resolved_batch_id,
                    original_filename=safe_name,
                    title=title,
                    medium=medium if medium in ("Kannada", "English") else "Unknown",
                    subject_name=subject_name_for_log,
                    category=category,
                    academic_year=year_label,
                    file_size_bytes=None,
                    storage_destination="NONE",
                    folder_path=folder_path,
                    upload_status="FAILED",
                    error_message=str(http_exc.detail),
                    uploaded_by_id=user.id,
                    uploaded_by_name=user.full_name,
                )
            )
            results.append({
                "filename": raw_filename,
                "title": title,
                "subject_name": subject_name_for_log,
                "medium": medium,
                "status": "FAILED",
                "error": str(http_exc.detail),
            })
        except Exception as exc:
            failed += 1
            err_msg = f"Unexpected upload error ({type(exc).__name__})."
            db.add(
                MaterialUploadHistory(
                    batch_id=resolved_batch_id,
                    original_filename=safe_name,
                    title=title,
                    medium=medium if medium in ("Kannada", "English") else "Unknown",
                    subject_name=subject_name_for_log,
                    category=category,
                    academic_year=year_label,
                    file_size_bytes=None,
                    storage_destination="NONE",
                    folder_path=folder_path,
                    upload_status="FAILED",
                    error_message=err_msg,
                    uploaded_by_id=user.id,
                    uploaded_by_name=user.full_name,
                )
            )
            results.append({
                "filename": raw_filename,
                "title": title,
                "subject_name": subject_name_for_log,
                "medium": medium,
                "status": "FAILED",
                "error": err_msg,
            })

    log_security_event(
        db,
        "BULK_MATERIAL_UPLOAD",
        f"{user.role} '{user.username}' bulk upload batch {resolved_batch_id}: {succeeded} succeeded, {failed} failed, {duplicates} duplicate(s).",
        actor=user,
        ip_address=ip,
    )
    db.commit()

    return {
        "batch_id": resolved_batch_id,
        "total": len(files),
        "succeeded": succeeded,
        "failed": failed,
        "duplicates": duplicates,
        "storage_mode": "GOOGLE_DRIVE" if settings.drive_is_configured else "LOCAL_PRIVATE",
        "results": results,
    }


# ---------------------------------------------------------------------------
# Student & Authorized Read / Protected Stream Endpoints
# ---------------------------------------------------------------------------
@router.get("/subjects")
def list_authorized_subjects(
    request: Request,
    medium: Optional[str] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cls_10 = db.query(ClassRoom).filter(ClassRoom.grade_level == 10).first()
    if not cls_10:
        return []

    if user.role == "STUDENT":
        student = _verify_student_material_access(db, request, user, requested_medium=medium)
        target_medium = student.medium
    else:
        target_medium = medium if medium in ("Kannada", "English") else None

    q = db.query(Subject).filter(Subject.class_id == cls_10.id, Subject.is_active.is_(True))
    if target_medium:
        q = q.filter(Subject.medium == target_medium)
    subjects = q.order_by(Subject.medium, Subject.name).all()
    return [{"id": s.id, "name": s.name, "code": s.code, "medium": s.medium} for s in subjects]


@router.get("", response_model=list[StudentMaterialOut])
def list_study_materials(
    request: Request,
    medium: Optional[str] = Query(None),
    subject_id: Optional[int] = Query(None),
    category: Optional[str] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cls_10 = db.query(ClassRoom).filter(ClassRoom.grade_level == 10).first()
    if not cls_10:
        return []

    q = db.query(StudyMaterial, Subject.name).join(Subject, StudyMaterial.subject_id == Subject.id).filter(
        StudyMaterial.class_id == cls_10.id,
        StudyMaterial.is_published.is_(True),
        StudyMaterial.status == "ACTIVE",
    )

    if user.role == "STUDENT":
        student = _verify_student_material_access(db, request, user, requested_medium=medium)
        q = q.filter(StudyMaterial.medium == student.medium)
        _log_access(db, request, user, "VIEW_LIST", student_code=student.student_id, details=f"Listed {student.medium} materials")
    else:
        if medium in ("Kannada", "English"):
            q = q.filter(StudyMaterial.medium == medium)

    if subject_id is not None:
        q = q.filter(StudyMaterial.subject_id == subject_id)
    if category:
        q = q.filter(StudyMaterial.category == category)

    rows = q.order_by(StudyMaterial.created_at.desc()).all()
    return [_serialize_safe_material(m, subj_name) for m, subj_name in rows]


@router.get("/{material_public_id}/viewer-meta")
def get_viewer_metadata(
    material_public_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns safe metadata + personalized watermark stamp (ZERO Drive URLs or file IDs!)."""
    material = db.query(StudyMaterial).filter(StudyMaterial.public_id == material_public_id).first()
    if not material:
        raise HTTPException(status_code=404, detail="Study material not found.")

    subject = db.query(Subject).filter(Subject.id == material.subject_id).first()
    now_str = datetime.now(timezone.utc).astimezone().strftime("%d-%m-%Y %I:%M %p")

    if user.role == "STUDENT":
        student = _verify_student_material_access(db, request, user, requested_medium=material.medium)
        if not material.is_published or material.status != "ACTIVE":
            raise HTTPException(status_code=404, detail="Study material is not available.")
        watermark = {
            "header": "JNANASIRI – CONFIDENTIAL STUDY MATERIAL",
            "student_name": student.full_name,
            "student_id": student.student_id,
            "class_name": "10th Standard",
            "medium": student.medium,
            "timestamp": now_str,
        }
    else:
        watermark = {
            "header": "JNANASIRI – CONFIDENTIAL STUDY MATERIAL",
            "student_name": f"{user.full_name} ({user.role})",
            "student_id": user.username,
            "class_name": "10th Standard",
            "medium": material.medium,
            "timestamp": now_str,
        }

    return {
        "material": _serialize_safe_material(material, subject.name if subject else ""),
        "watermark": watermark,
    }


@router.get("/{material_public_id}/stream")
def stream_protected_material(
    material_public_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Protected authenticated backend proxy stream.
    - Checks role, 10th Standard restriction, and medium isolation on EVERY request.
    - Logs access to material_access_logs.
    - Streams bytes directly from private storage or Google Drive API.
    - NEVER exposes Google Drive URL, file ID, or public links.
    - Sets strict no-store, inline, nosniff, DENY headers.
    """
    material = db.query(StudyMaterial).filter(StudyMaterial.public_id == material_public_id).first()
    if not material:
        raise HTTPException(status_code=404, detail="Study material not found.")

    student_code = None
    if user.role == "STUDENT":
        student = _verify_student_material_access(db, request, user, requested_medium=material.medium)
        student_code = student.student_id
        if not material.is_published or material.status != "ACTIVE":
            raise HTTPException(status_code=404, detail="Study material not available.")

    if material.source_type == "GOOGLE_DRIVE":
        if not material.drive_file_id:
            raise HTTPException(status_code=503, detail="Document source is not linked yet.")
        file_bytes = drive_service.download_file_bytes(material.drive_file_id)
    else:
        file_bytes = read_private_file(material.storage_key or "")

    _log_access(
        db,
        request,
        user,
        "VIEW_CONTENT",
        material_id=material.id,
        student_code=student_code,
        details=f"Streamed '{material.title}' ({material.medium})",
    )

    headers = {
        "Cache-Control": "no-store, no-cache, must-revalidate, private, max-age=0",
        "Pragma": "no-cache",
        "Expires": "0",
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Content-Disposition": "inline",
        "Referrer-Policy": "no-referrer",
        "X-Robots-Tag": "noindex, nofollow, noarchive",
    }
    return Response(content=file_bytes, media_type=material.mime_type or "application/pdf", headers=headers)

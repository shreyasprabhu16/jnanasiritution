from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    AcademicYear,
    Announcement,
    Attendance,
    AttendanceAuditLog,
    ClassRoom,
    MaterialAccessLog,
    Student,
    StudyMaterial,
    Subject,
    Teacher,
    User,
)
from app.schemas import AnnouncementCreateRequest, AttendanceBulkSaveRequest, MaterialUpdateRequest
from app.security import check_role_permission, get_client_ip, log_security_event, require_roles, verify_csrf
from app.services.attendance_service import (
    compute_student_attendance_summary,
    get_below_threshold_students,
    is_holiday,
)
from app.services.storage_service import delete_private_file, save_private_pdf

router = APIRouter(prefix="/api/teacher", tags=["Teacher Dashboard"])


def _get_teacher_and_assignments(db: Session, user: User) -> tuple[Teacher, set[tuple[int, str]]]:
    teacher = db.query(Teacher).filter(Teacher.user_id == user.id).first()
    if not teacher or teacher.status != "ACTIVE":
        raise HTTPException(status_code=403, detail="Active teacher account not found.")
    pairs = {(a.class_id, a.medium) for a in teacher.assignments}
    return teacher, pairs


def _ensure_assigned(pairs: set[tuple[int, str]], class_id: int, medium: str) -> None:
    if (class_id, medium) not in pairs:
        raise HTTPException(
            status_code=403,
            detail="You are not assigned to this class and medium.",
        )


@router.get("/dashboard")
def get_teacher_dashboard(
    user: User = Depends(require_roles("TEACHER")),
    db: Session = Depends(get_db),
):
    teacher, pairs = _get_teacher_and_assignments(db, user)
    assigned_list = []
    total_students = 0
    today = date.today()
    today_present = 0
    today_absent = 0

    for class_id, medium in sorted(pairs):
        cls = db.query(ClassRoom).filter(ClassRoom.id == class_id).first()
        if not cls:
            continue
        st_count = (
            db.query(Student)
            .filter(Student.class_id == class_id, Student.medium == medium, Student.status == "APPROVED")
            .count()
        )
        total_students += st_count
        att_today = (
            db.query(Attendance)
            .filter(
                Attendance.class_id == class_id,
                Attendance.medium == medium,
                Attendance.attendance_date == today,
            )
            .all()
        )
        p = sum(1 for r in att_today if r.status == "PRESENT")
        a = sum(1 for r in att_today if r.status == "ABSENT")
        today_present += p
        today_absent += a
        assigned_list.append({
            "class_id": cls.id,
            "grade_level": cls.grade_level,
            "class_name": cls.name,
            "medium": medium,
            "student_count": st_count,
            "today_present": p,
            "today_absent": a,
        })

    below_75 = get_below_threshold_students(db, allowed_pairs=pairs) if pairs else []

    cls_10 = db.query(ClassRoom).filter(ClassRoom.grade_level == 10).first()
    materials_count = (
        db.query(StudyMaterial).filter(StudyMaterial.class_id == cls_10.id).count() if cls_10 else 0
    )

    return {
        "teacher": {
            "teacher_code": teacher.teacher_code,
            "full_name": teacher.full_name,
            "mobile_number": teacher.mobile_number,
            "email": teacher.email,
        },
        "assigned_classes": assigned_list,
        "stats": {
            "total_assigned_students": total_students,
            "today_present": today_present,
            "today_absent": today_absent,
            "below_75_count": len(below_75),
            "materials_count": materials_count,
        },
        "below_75_students": below_75[:15],
    }


@router.get("/students")
def list_assigned_students(
    class_grade: Optional[int] = Query(None),
    medium: Optional[str] = Query(None),
    user: User = Depends(require_roles("TEACHER")),
    db: Session = Depends(get_db),
):
    _, pairs = _get_teacher_and_assignments(db, user)
    if not pairs:
        return []

    q = db.query(Student).join(ClassRoom, Student.class_id == ClassRoom.id).filter(Student.status == "APPROVED")
    if class_grade is not None:
        q = q.filter(ClassRoom.grade_level == class_grade)
    if medium:
        q = q.filter(Student.medium == medium)

    students = q.order_by(ClassRoom.grade_level, Student.medium, Student.full_name).all()
    results = []
    for st in students:
        if (st.class_id, st.medium) not in pairs:
            continue
        summary = compute_student_attendance_summary(db, st)
        results.append({
            "student_id": st.student_id,
            "full_name": st.full_name,
            "gender": st.gender,
            "class_name": st.classroom.name,
            "grade_level": st.classroom.grade_level,
            "medium": st.medium,
            "parent_name": st.parent_name,
            "parent_mobile": st.parent_mobile,
            "school_name": st.school_name,
            "attendance_percentage": summary["attendance_percentage"],
            "eligibility_status": summary["eligibility_status"],
            "is_below_75": summary["is_below_75"],
        })
    return results


@router.get("/attendance")
def get_attendance_sheet(
    class_grade: int = Query(..., ge=8, le=10),
    medium: str = Query(...),
    attendance_date: date = Query(...),
    user: User = Depends(require_roles("TEACHER")),
    db: Session = Depends(get_db),
):
    _, pairs = _get_teacher_and_assignments(db, user)
    cls = db.query(ClassRoom).filter(ClassRoom.grade_level == class_grade).first()
    if not cls:
        raise HTTPException(status_code=404, detail="Class not found.")
    _ensure_assigned(pairs, cls.id, medium)

    holiday = is_holiday(db, attendance_date, cls.id, medium)
    students = (
        db.query(Student)
        .filter(Student.class_id == cls.id, Student.medium == medium, Student.status == "APPROVED")
        .order_by(Student.full_name)
        .all()
    )
    existing = {
        r.student_id_fk: r
        for r in db.query(Attendance)
        .filter(
            Attendance.class_id == cls.id,
            Attendance.medium == medium,
            Attendance.attendance_date == attendance_date,
        )
        .all()
    }

    rows = []
    for st in students:
        att = existing.get(st.id)
        rows.append({
            "student_id": st.student_id,
            "full_name": st.full_name,
            "status": att.status if att else ("HOLIDAY" if holiday else None),
            "remarks": att.remarks if att else (holiday.title if holiday else ""),
            "already_marked": att is not None,
        })

    return {
        "class_name": cls.name,
        "grade_level": cls.grade_level,
        "medium": medium,
        "attendance_date": attendance_date,
        "is_holiday": holiday is not None,
        "holiday_title": holiday.title if holiday else None,
        "students": rows,
    }


@router.post("/attendance")
def save_attendance(
    payload: AttendanceBulkSaveRequest,
    request: Request,
    user: User = Depends(require_roles("TEACHER")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    if not check_role_permission(db, "TEACHER", "take_attendance"):
        raise HTTPException(status_code=403, detail="Attendance taking is currently disabled by Admin.")

    _, pairs = _get_teacher_and_assignments(db, user)
    cls = db.query(ClassRoom).filter(ClassRoom.grade_level == payload.class_grade).first()
    if not cls:
        raise HTTPException(status_code=404, detail="Class not found.")
    _ensure_assigned(pairs, cls.id, payload.medium)

    if payload.attendance_date > date.today():
        raise HTTPException(status_code=400, detail="Attendance cannot be marked for future dates.")

    holiday = is_holiday(db, payload.attendance_date, cls.id, payload.medium)
    if holiday:
        raise HTTPException(
            status_code=400,
            detail=f"{payload.attendance_date} is marked as a holiday ({holiday.title}). Holidays are not counted as absent.",
        )

    year = db.query(AcademicYear).filter(AcademicYear.is_current.is_(True)).first()
    if not year:
        raise HTTPException(status_code=400, detail="No active academic year configured.")

    can_edit_existing = check_role_permission(db, "TEACHER", "edit_attendance")
    seen_ids: set[str] = set()
    created = 0
    updated = 0

    for entry in payload.entries:
        if entry.student_id in seen_ids:
            continue  # prevent duplicate rows in the same request
        seen_ids.add(entry.student_id)

        student = (
            db.query(Student)
            .filter(
                Student.student_id == entry.student_id,
                Student.class_id == cls.id,
                Student.medium == payload.medium,
                Student.status == "APPROVED",
            )
            .first()
        )
        if not student:
            continue

        existing = (
            db.query(Attendance)
            .filter(Attendance.student_id_fk == student.id, Attendance.attendance_date == payload.attendance_date)
            .first()
        )
        if existing:
            if existing.status != entry.status or (entry.remarks and entry.remarks != existing.remarks):
                if not can_edit_existing:
                    raise HTTPException(
                        status_code=403,
                        detail="Editing previously saved attendance requires Admin authorization.",
                    )
                old_status = existing.status
                existing.status = entry.status
                existing.remarks = entry.remarks
                existing.updated_by_id = user.id
                db.add(
                    AttendanceAuditLog(
                        attendance_id=existing.id,
                        student_id_fk=student.id,
                        attendance_date=payload.attendance_date,
                        action="UPDATED",
                        old_status=old_status,
                        new_status=entry.status,
                        reason=payload.edit_reason or "Updated by assigned teacher",
                        changed_by_id=user.id,
                    )
                )
                updated += 1
        else:
            row = Attendance(
                student_id_fk=student.id,
                class_id=cls.id,
                medium=payload.medium,
                academic_year_id=year.id,
                attendance_date=payload.attendance_date,
                status=entry.status,
                remarks=entry.remarks,
                marked_by_id=user.id,
            )
            db.add(row)
            db.flush()
            db.add(
                AttendanceAuditLog(
                    attendance_id=row.id,
                    student_id_fk=student.id,
                    attendance_date=payload.attendance_date,
                    action="MARKED",
                    old_status=None,
                    new_status=entry.status,
                    reason=entry.remarks,
                    changed_by_id=user.id,
                )
            )
            created += 1

    log_security_event(
        db,
        "ATTENDANCE_SAVED",
        f"Teacher '{user.username}' saved attendance for {cls.name} ({payload.medium}) on {payload.attendance_date}: {created} new, {updated} updated.",
        actor=user,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {
        "message": f"Attendance saved successfully ({created} recorded, {updated} updated).",
        "created": created,
        "updated": updated,
    }


@router.get("/below-75")
def get_teacher_below_75(
    user: User = Depends(require_roles("TEACHER")),
    db: Session = Depends(get_db),
):
    _, pairs = _get_teacher_and_assignments(db, user)
    if not pairs:
        return []
    return get_below_threshold_students(db, allowed_pairs=pairs)


# ---------------------------------------------------------------------------
# Teacher Study Materials (10th Standard ONLY)
# ---------------------------------------------------------------------------
@router.get("/materials")
def list_teacher_materials(
    medium: Optional[str] = Query(None),
    user: User = Depends(require_roles("TEACHER")),
    db: Session = Depends(get_db),
):
    cls_10 = db.query(ClassRoom).filter(ClassRoom.grade_level == 10).first()
    if not cls_10:
        return []
    q = db.query(StudyMaterial, Subject.name).join(Subject, StudyMaterial.subject_id == Subject.id).filter(
        StudyMaterial.class_id == cls_10.id
    )
    if medium in ("Kannada", "English"):
        q = q.filter(StudyMaterial.medium == medium)
    rows = q.order_by(StudyMaterial.created_at.desc()).all()
    return [
        {
            "id": m.public_id,
            "title": m.title,
            "description": m.description,
            "medium": m.medium,
            "subject_id": m.subject_id,
            "subject_name": subj_name,
            "category": m.category,
            "chapter_name": m.chapter_name,
            "mime_type": m.mime_type,
            "page_count": m.page_count,
            "is_published": m.is_published,
            "source_type": m.source_type,
            "file_size_bytes": m.file_size_bytes,
            "created_at": m.created_at,
        }
        for m, subj_name in rows
    ]


@router.post("/materials", status_code=201)
async def upload_study_material_teacher(
    request: Request,
    title: str = Form(...),
    medium: str = Form(...),
    subject_id: int = Form(...),
    category: str = Form("Chapter-wise Notes"),
    chapter_name: str = Form(""),
    description: str = Form(""),
    is_published: bool = Form(True),
    file: UploadFile = File(...),
    user: User = Depends(require_roles("TEACHER")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    if not check_role_permission(db, "TEACHER", "upload_materials"):
        raise HTTPException(status_code=403, detail="Uploading materials is currently disabled by Admin.")
    if medium not in ("Kannada", "English"):
        raise HTTPException(status_code=400, detail="Medium must be Kannada or English.")

    cls_10 = db.query(ClassRoom).filter(ClassRoom.grade_level == 10).first()
    subject = (
        db.query(Subject)
        .filter(Subject.id == subject_id, Subject.class_id == cls_10.id, Subject.medium == medium)
        .first()
    )
    if not subject:
        raise HTTPException(status_code=400, detail="Selected subject does not belong to 10th Standard and chosen medium.")

    data = await file.read()
    storage_key, size_bytes, page_count = save_private_pdf(data, file.content_type or "application/pdf")

    mat = StudyMaterial(
        title=title.strip(),
        description=description.strip() or None,
        class_id=cls_10.id,
        medium=medium,
        subject_id=subject.id,
        category=category,
        chapter_name=chapter_name.strip() or None,
        source_type="LOCAL",
        storage_key=storage_key,
        mime_type="application/pdf",
        file_size_bytes=size_bytes,
        page_count=page_count,
        is_published=is_published,
        uploaded_by_id=user.id,
    )
    db.add(mat)
    db.flush()
    db.add(
        MaterialAccessLog(
            material_id=mat.id,
            user_id=user.id,
            action="UPLOAD",
            ip_address=get_client_ip(request),
            details=f"Teacher uploaded '{mat.title}' ({medium} / {subject.name})",
        )
    )
    db.commit()
    return {"id": mat.public_id, "message": "10th Standard study material uploaded securely."}


@router.patch("/materials/{material_public_id}")
def update_teacher_material(
    material_public_id: str,
    payload: MaterialUpdateRequest,
    request: Request,
    user: User = Depends(require_roles("TEACHER")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    mat = db.query(StudyMaterial).filter(StudyMaterial.public_id == material_public_id).first()
    if not mat:
        raise HTTPException(status_code=404, detail="Material not found.")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(mat, field, val)
    db.commit()
    return {"message": "Study material updated."}


@router.delete("/materials/{material_public_id}")
def delete_teacher_material(
    material_public_id: str,
    request: Request,
    user: User = Depends(require_roles("TEACHER")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    mat = db.query(StudyMaterial).filter(StudyMaterial.public_id == material_public_id).first()
    if not mat:
        raise HTTPException(status_code=404, detail="Material not found.")
    if mat.source_type == "LOCAL":
        delete_private_file(mat.storage_key)
    db.add(
        MaterialAccessLog(
            material_id=None,
            user_id=user.id,
            action="DELETE",
            ip_address=get_client_ip(request),
            details=f"Deleted '{mat.title}' ({mat.medium})",
        )
    )
    db.delete(mat)
    db.commit()
    return {"message": "Study material removed."}


# ---------------------------------------------------------------------------
# Teacher Announcements
# ---------------------------------------------------------------------------
@router.get("/announcements")
def list_teacher_announcements(
    user: User = Depends(require_roles("TEACHER")),
    db: Session = Depends(get_db),
):
    items = db.query(Announcement).order_by(Announcement.created_at.desc()).limit(30).all()
    return [
        {
            "id": a.id,
            "title": a.title,
            "content": a.content,
            "target_role": a.target_role,
            "target_medium": a.target_medium,
            "priority": a.priority,
            "is_published": a.is_published,
            "created_at": a.created_at,
        }
        for a in items
    ]


@router.post("/announcements", status_code=201)
def create_teacher_announcement(
    payload: AnnouncementCreateRequest,
    request: Request,
    user: User = Depends(require_roles("TEACHER")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    if not check_role_permission(db, "TEACHER", "publish_announcements"):
        raise HTTPException(status_code=403, detail="Publishing announcements is disabled by Admin.")
    cls_id = None
    if payload.target_class_grade:
        cls = db.query(ClassRoom).filter(ClassRoom.grade_level == payload.target_class_grade).first()
        cls_id = cls.id if cls else None

    ann = Announcement(
        title=payload.title.strip(),
        content=payload.content.strip(),
        target_role=payload.target_role,
        target_class_id=cls_id,
        target_medium=payload.target_medium,
        priority=payload.priority,
        is_published=payload.is_published,
        created_by_id=user.id,
    )
    db.add(ann)
    db.commit()
    return {"id": ann.id, "message": "Announcement published."}

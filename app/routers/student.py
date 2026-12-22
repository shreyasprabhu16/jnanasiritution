from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Announcement, Attendance, ClassRoom, Student, User
from app.security import require_roles
from app.services.attendance_service import compute_student_attendance_summary

router = APIRouter(prefix="/api/student", tags=["Student Dashboard"])


def _get_student_for_user(db: Session, user: User) -> Student:
    student = db.query(Student).filter(Student.user_id == user.id).first()
    if not student or student.status != "APPROVED":
        raise HTTPException(status_code=403, detail="Active student profile not found.")
    return student


@router.get("/dashboard")
def get_student_dashboard(
    user: User = Depends(require_roles("STUDENT")),
    db: Session = Depends(get_db),
):
    student = _get_student_for_user(db, user)
    cls = db.query(ClassRoom).filter(ClassRoom.id == student.class_id).first()
    att_summary = compute_student_attendance_summary(db, student)

    announcements = (
        db.query(Announcement)
        .filter(
            Announcement.is_published.is_(True),
            Announcement.target_role.in_(["ALL", "STUDENT"]),
            or_(Announcement.target_class_id.is_(None), Announcement.target_class_id == student.class_id),
            or_(Announcement.target_medium.is_(None), Announcement.target_medium == student.medium),
        )
        .order_by(Announcement.created_at.desc())
        .limit(10)
        .all()
    )

    recent_attendance = (
        db.query(Attendance)
        .filter(Attendance.student_id_fk == student.id)
        .order_by(Attendance.attendance_date.desc())
        .limit(10)
        .all()
    )

    materials_allowed = bool(cls and cls.grade_level == 10 and cls.materials_enabled)

    return {
        "profile": {
            "student_id": student.student_id,
            "full_name": student.full_name,
            "username": user.username,
            "gender": student.gender,
            "parent_name": student.parent_name,
            "parent_mobile": student.parent_mobile,
            "address": student.address,
            "class_name": cls.name if cls else "",
            "grade_level": cls.grade_level if cls else None,
            "medium": student.medium,
            "school_name": student.school_name,
            "academic_year": student.academic_year.name if student.academic_year else "",
            "emergency_contact": student.emergency_contact,
            "materials_allowed": materials_allowed,
        },
        "attendance": att_summary,
        "recent_attendance": [
            {
                "attendance_date": a.attendance_date,
                "status": a.status,
                "remarks": a.remarks,
            }
            for a in recent_attendance
        ],
        "announcements": [
            {
                "id": an.id,
                "title": an.title,
                "content": an.content,
                "priority": an.priority,
                "created_at": an.created_at,
            }
            for an in announcements
        ],
    }


@router.get("/attendance")
def get_student_attendance_history(
    month: int | None = Query(None, ge=1, le=12),
    year: int | None = Query(None, ge=2020, le=2050),
    user: User = Depends(require_roles("STUDENT")),
    db: Session = Depends(get_db),
):
    student = _get_student_for_user(db, user)
    summary = compute_student_attendance_summary(db, student)
    records = (
        db.query(Attendance)
        .filter(Attendance.student_id_fk == student.id)
        .order_by(Attendance.attendance_date.desc())
        .all()
    )
    filtered = []
    for r in records:
        if month and r.attendance_date.month != month:
            continue
        if year and r.attendance_date.year != year:
            continue
        filtered.append({
            "attendance_date": r.attendance_date,
            "status": r.status,
            "remarks": r.remarks,
        })
    return {
        "summary": summary,
        "history": filtered,
    }


@router.get("/announcements")
def get_student_announcements(
    user: User = Depends(require_roles("STUDENT")),
    db: Session = Depends(get_db),
):
    student = _get_student_for_user(db, user)
    items = (
        db.query(Announcement)
        .filter(
            Announcement.is_published.is_(True),
            Announcement.target_role.in_(["ALL", "STUDENT"]),
            or_(Announcement.target_class_id.is_(None), Announcement.target_class_id == student.class_id),
            or_(Announcement.target_medium.is_(None), Announcement.target_medium == student.medium),
        )
        .order_by(Announcement.created_at.desc())
        .all()
    )
    return [
        {
            "id": a.id,
            "title": a.title,
            "content": a.content,
            "priority": a.priority,
            "created_at": a.created_at,
        }
        for a in items
    ]

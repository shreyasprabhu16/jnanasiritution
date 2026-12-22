from __future__ import annotations

from datetime import date, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Attendance, ClassRoom, Student, StudyMaterial, Subject, Teacher, User
from app.security import require_roles
from app.services.attendance_service import (
    compute_student_attendance_summary,
    get_below_threshold_students,
    get_class_medium_attendance_summary,
    get_monthly_attendance_trend,
)
from app.services.report_service import generate_excel_bytes, generate_pdf_bytes

router = APIRouter(prefix="/api/reports", tags=["Reports & Analytics"])

ReportType = Literal[
    "daily",
    "weekly",
    "monthly",
    "student-wise",
    "class-wise",
    "medium-wise",
    "below-75",
    "registration",
    "materials",
]


def _allowed_teacher_pairs(db: Session, user: User) -> Optional[set[tuple[int, str]]]:
    if user.role == "ADMIN":
        return None
    teacher = db.query(Teacher).filter(Teacher.user_id == user.id).first()
    if not teacher:
        return set()
    return {(a.class_id, a.medium) for a in teacher.assignments}


def _build_report_table(
    db: Session,
    report_type: str,
    user: User,
    target_date: Optional[date] = None,
    month: Optional[int] = None,
    year: Optional[int] = None,
    class_grade: Optional[int] = None,
    medium: Optional[str] = None,
) -> tuple[str, list[str], list[list]]:
    pairs = _allowed_teacher_pairs(db, user)
    today = target_date or date.today()
    cls_filter_id = None
    if class_grade:
        c = db.query(ClassRoom).filter(ClassRoom.grade_level == class_grade).first()
        cls_filter_id = c.id if c else -1

    if report_type == "daily":
        title = f"Daily Attendance Report ({today.strftime('%d-%m-%Y')})"
        headers = ["Student ID", "Student Name", "Class", "Medium", "Date", "Status", "Remarks"]
        q = (
            db.query(Attendance, Student, ClassRoom)
            .join(Student, Attendance.student_id_fk == Student.id)
            .join(ClassRoom, Attendance.class_id == ClassRoom.id)
            .filter(Attendance.attendance_date == today)
        )
        if cls_filter_id:
            q = q.filter(Attendance.class_id == cls_filter_id)
        if medium:
            q = q.filter(Attendance.medium == medium)
        rows = []
        for a, s, c in q.order_by(ClassRoom.grade_level, Attendance.medium, Student.full_name).all():
            if pairs is not None and (a.class_id, a.medium) not in pairs:
                continue
            rows.append([s.student_id, s.full_name, c.name, a.medium, str(a.attendance_date), a.status, a.remarks or ""])
        return title, headers, rows

    if report_type == "weekly":
        start = today - timedelta(days=6)
        title = f"Weekly Attendance Report ({start.strftime('%d-%m-%Y')} to {today.strftime('%d-%m-%Y')})"
        headers = ["Student ID", "Student Name", "Class", "Medium", "Working Days", "Present", "Absent", "Percentage", "Status"]
        q = db.query(Student).filter(Student.status == "APPROVED")
        if cls_filter_id:
            q = q.filter(Student.class_id == cls_filter_id)
        if medium:
            q = q.filter(Student.medium == medium)
        rows = []
        for s in q.order_by(Student.class_id, Student.medium, Student.full_name).all():
            if pairs is not None and (s.class_id, s.medium) not in pairs:
                continue
            sm = compute_student_attendance_summary(db, s, start_date=start, end_date=today)
            rows.append([sm["student_id"], sm["full_name"], sm["class_name"], sm["medium"], sm["total_working_days"], sm["present_days"], sm["absent_days"], f"{sm['attendance_percentage']}%", sm["eligibility_status"]])
        return title, headers, rows

    if report_type == "monthly":
        m = month or today.month
        y = year or today.year
        start = date(y, m, 1)
        end = (date(y + 1, 1, 1) - timedelta(days=1)) if m == 12 else (date(y, m + 1, 1) - timedelta(days=1))
        title = f"Monthly Attendance Report ({start.strftime('%B %Y')})"
        headers = ["Student ID", "Student Name", "Class", "Medium", "Working Days", "Present", "Absent", "Percentage", "Status"]
        q = db.query(Student).filter(Student.status == "APPROVED")
        if cls_filter_id:
            q = q.filter(Student.class_id == cls_filter_id)
        if medium:
            q = q.filter(Student.medium == medium)
        rows = []
        for s in q.order_by(Student.class_id, Student.medium, Student.full_name).all():
            if pairs is not None and (s.class_id, s.medium) not in pairs:
                continue
            sm = compute_student_attendance_summary(db, s, start_date=start, end_date=end)
            rows.append([sm["student_id"], sm["full_name"], sm["class_name"], sm["medium"], sm["total_working_days"], sm["present_days"], sm["absent_days"], f"{sm['attendance_percentage']}%", sm["eligibility_status"]])
        return title, headers, rows

    if report_type == "student-wise":
        title = "Student-wise Overall Attendance Report"
        headers = ["Student ID", "Student Name", "Class", "Medium", "Working Days", "Present", "Absent", "Percentage", "Eligibility"]
        q = db.query(Student).filter(Student.status == "APPROVED")
        if cls_filter_id:
            q = q.filter(Student.class_id == cls_filter_id)
        if medium:
            q = q.filter(Student.medium == medium)
        rows = []
        for s in q.order_by(Student.class_id, Student.medium, Student.full_name).all():
            if pairs is not None and (s.class_id, s.medium) not in pairs:
                continue
            sm = compute_student_attendance_summary(db, s)
            rows.append([sm["student_id"], sm["full_name"], sm["class_name"], sm["medium"], sm["total_working_days"], sm["present_days"], sm["absent_days"], f"{sm['attendance_percentage']}%", sm["eligibility_status"]])
        return title, headers, rows

    if report_type == "class-wise":
        title = "Class-wise Attendance Summary"
        headers = ["Class", "Medium", "Students", "Present Marks", "Absent Marks", "Percentage", "Below 75%"]
        data = get_class_medium_attendance_summary(db)
        rows = [
            [d["class_name"], d["medium"], d["total_students"], d["present_count"], d["absent_count"], f"{d['attendance_percentage']}%", d["below_75_count"]]
            for d in data
            if pairs is None or (d["class_id"], d["medium"]) in pairs
        ]
        return title, headers, rows

    if report_type == "medium-wise":
        title = "Medium-wise Attendance Summary"
        headers = ["Medium", "Total Students", "Present Marks", "Absent Marks", "Percentage", "Below 75%"]
        data = get_class_medium_attendance_summary(db)
        rows = []
        for med in ("Kannada", "English"):
            filtered = [d for d in data if d["medium"] == med and (pairs is None or (d["class_id"], d["medium"]) in pairs)]
            p = sum(d["present_count"] for d in filtered)
            a = sum(d["absent_count"] for d in filtered)
            pct = round((p / (p + a)) * 100.0, 2) if (p + a) > 0 else 0.0
            rows.append([med, sum(d["total_students"] for d in filtered), p, a, f"{pct}%", sum(d["below_75_count"] for d in filtered)])
        return title, headers, rows

    if report_type == "below-75":
        title = "Students Below 75% Attendance Report"
        headers = ["Student ID", "Student Name", "Class", "Medium", "Working Days", "Present", "Absent", "Percentage", "Status"]
        data = get_below_threshold_students(db, class_id=cls_filter_id, medium=medium, allowed_pairs=pairs)
        rows = [
            [d["student_id"], d["full_name"], d["class_name"], d["medium"], d["total_working_days"], d["present_days"], d["absent_days"], f"{d['attendance_percentage']}%", d["eligibility_status"]]
            for d in data
        ]
        return title, headers, rows

    if report_type == "registration":
        title = "Student Registration Report"
        headers = ["Student ID", "Student Name", "DOB", "Gender", "Class", "Medium", "Parent Name", "Parent Mobile", "Status"]
        q = db.query(Student).join(ClassRoom, Student.class_id == ClassRoom.id)
        if cls_filter_id:
            q = q.filter(Student.class_id == cls_filter_id)
        if medium:
            q = q.filter(Student.medium == medium)
        rows = []
        for s in q.order_by(Student.created_at.desc()).all():
            if pairs is not None and (s.class_id, s.medium) not in pairs:
                continue
            rows.append([s.student_id, s.full_name, str(s.date_of_birth), s.gender, s.classroom.name, s.medium, s.parent_name, s.parent_mobile, s.status])
        return title, headers, rows

    # materials
    title = "10th Standard Study Materials Report"
    headers = ["Title", "Medium", "Subject", "Category", "Chapter", "Pages", "Published"]
    q = db.query(StudyMaterial, Subject.name).join(Subject, StudyMaterial.subject_id == Subject.id)
    if medium:
        q = q.filter(StudyMaterial.medium == medium)
    rows = [
        [m.title, m.medium, subj, m.category, m.chapter_name or "-", m.page_count or "-", "Yes" if m.is_published else "No"]
        for m, subj in q.order_by(StudyMaterial.medium, Subject.name, StudyMaterial.title).all()
    ]
    return title, headers, rows


@router.get("/{report_type}")
def get_report_data(
    report_type: ReportType,
    target_date: Optional[date] = Query(None),
    month: Optional[int] = Query(None, ge=1, le=12),
    year: Optional[int] = Query(None, ge=2020, le=2050),
    class_grade: Optional[int] = Query(None, ge=8, le=10),
    medium: Optional[str] = Query(None),
    user: User = Depends(require_roles("ADMIN", "TEACHER")),
    db: Session = Depends(get_db),
):
    title, headers, rows = _build_report_table(db, report_type, user, target_date, month, year, class_grade, medium)
    return {
        "title": title,
        "headers": headers,
        "rows": rows,
        "total_rows": len(rows),
    }


@router.get("/{report_type}/export")
def export_report(
    report_type: ReportType,
    format: Literal["excel", "pdf"] = Query("excel"),
    target_date: Optional[date] = Query(None),
    month: Optional[int] = Query(None, ge=1, le=12),
    year: Optional[int] = Query(None, ge=2020, le=2050),
    class_grade: Optional[int] = Query(None, ge=8, le=10),
    medium: Optional[str] = Query(None),
    user: User = Depends(require_roles("ADMIN", "TEACHER")),
    db: Session = Depends(get_db),
):
    title, headers, rows = _build_report_table(db, report_type, user, target_date, month, year, class_grade, medium)
    filename_base = f"jnanasiri_{report_type}_report_{date.today().isoformat()}"

    if format == "excel":
        data = generate_excel_bytes(title, headers, rows)
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename_base}.xlsx"'},
        )
    else:
        data = generate_pdf_bytes(title, headers, rows)
        return Response(
            content=data,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename_base}.pdf"'},
        )


@router.get("/analytics/monthly-trend")
def monthly_trend_analytics(
    months: int = Query(6, ge=1, le=12),
    class_grade: Optional[int] = Query(None),
    medium: Optional[str] = Query(None),
    user: User = Depends(require_roles("ADMIN", "TEACHER")),
    db: Session = Depends(get_db),
):
    cls_id = None
    if class_grade:
        cls = db.query(ClassRoom).filter(ClassRoom.grade_level == class_grade).first()
        cls_id = cls.id if cls else None
    return get_monthly_attendance_trend(db, months=months, class_id=cls_id, medium=medium)

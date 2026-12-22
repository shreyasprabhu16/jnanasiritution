from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Attendance, ClassRoom, Holiday, SiteSetting, Student

settings = get_settings()


def get_min_attendance_threshold(db: Session) -> float:
    setting = db.query(SiteSetting).filter(SiteSetting.key == "min_attendance_percentage").first()
    if setting:
        try:
            return float(setting.value)
        except ValueError:
            pass
    return float(settings.MIN_ATTENDANCE_PERCENTAGE)


def classify_attendance_status(percentage: float, working_days: int, threshold: float = 75.0) -> str:
    if working_days == 0:
        return "No Data"
    if percentage >= 90.0:
        return "Excellent"
    if percentage >= threshold:
        return "Eligible"
    if percentage >= 60.0:
        return "Warning"
    return "Critical Warning"


def is_holiday(
    db: Session,
    target_date: date,
    class_id: Optional[int] = None,
    medium: Optional[str] = None,
) -> Optional[Holiday]:
    rows = db.query(Holiday).filter(Holiday.holiday_date == target_date).all()
    for h in rows:
        class_match = h.class_id is None or (class_id is not None and h.class_id == class_id)
        medium_match = h.medium is None or (medium is not None and h.medium == medium)
        if class_match and medium_match:
            return h
    return None


def compute_student_attendance_summary(
    db: Session,
    student: Student,
    *,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    threshold: Optional[float] = None,
) -> dict:
    if threshold is None:
        threshold = get_min_attendance_threshold(db)

    q = db.query(Attendance).filter(Attendance.student_id_fk == student.id)
    if start_date:
        q = q.filter(Attendance.attendance_date >= start_date)
    if end_date:
        q = q.filter(Attendance.attendance_date <= end_date)

    records = q.order_by(Attendance.attendance_date.desc()).all()

    present_days = 0
    absent_days = 0
    holiday_days = 0

    for r in records:
        if r.status == "HOLIDAY":
            holiday_days += 1
            continue
        if is_holiday(db, r.attendance_date, student.class_id, student.medium):
            holiday_days += 1
            continue
        if r.status == "PRESENT":
            present_days += 1
        elif r.status == "ABSENT":
            absent_days += 1

    working_days = present_days + absent_days
    percentage = round((present_days / working_days) * 100.0, 2) if working_days > 0 else 0.0
    eligibility_status = classify_attendance_status(percentage, working_days, threshold)
    is_below_threshold = working_days > 0 and percentage < threshold

    return {
        "student_db_id": student.id,
        "student_id": student.student_id,
        "full_name": student.full_name,
        "class_id": student.class_id,
        "grade_level": student.classroom.grade_level if student.classroom else None,
        "class_name": student.classroom.name if student.classroom else "",
        "medium": student.medium,
        "total_working_days": working_days,
        "present_days": present_days,
        "absent_days": absent_days,
        "holiday_days": holiday_days,
        "attendance_percentage": percentage,
        "min_required_percentage": threshold,
        "eligibility_status": eligibility_status,
        "is_eligible": working_days == 0 or percentage >= threshold,
        "is_below_75": is_below_threshold,
    }


def get_below_threshold_students(
    db: Session,
    *,
    class_id: Optional[int] = None,
    medium: Optional[str] = None,
    allowed_pairs: Optional[set[tuple[int, str]]] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> list[dict]:
    threshold = get_min_attendance_threshold(db)
    q = db.query(Student).filter(Student.status == "APPROVED")
    if class_id is not None:
        q = q.filter(Student.class_id == class_id)
    if medium is not None:
        q = q.filter(Student.medium == medium)

    students = q.order_by(Student.class_id, Student.medium, Student.full_name).all()
    flagged = []
    for st in students:
        if allowed_pairs is not None and (st.class_id, st.medium) not in allowed_pairs:
            continue
        summary = compute_student_attendance_summary(
            db, st, start_date=start_date, end_date=end_date, threshold=threshold
        )
        if summary["is_below_75"]:
            flagged.append(summary)
    return flagged


def get_monthly_attendance_trend(
    db: Session,
    *,
    months: int = 6,
    class_id: Optional[int] = None,
    medium: Optional[str] = None,
) -> list[dict]:
    today = date.today()
    results = []
    for i in range(months - 1, -1, -1):
        # First day of target month
        year = today.year
        month = today.month - i
        while month <= 0:
            month += 12
            year -= 1
        m_start = date(year, month, 1)
        if month == 12:
            m_end = date(year + 1, 1, 1) - timedelta(days=1)
        else:
            m_end = date(year, month + 1, 1) - timedelta(days=1)

        q = db.query(Attendance).filter(
            Attendance.attendance_date >= m_start,
            Attendance.attendance_date <= m_end,
            Attendance.status.in_(["PRESENT", "ABSENT"]),
        )
        if class_id is not None:
            q = q.filter(Attendance.class_id == class_id)
        if medium is not None:
            q = q.filter(Attendance.medium == medium)

        rows = q.all()
        present = sum(1 for r in rows if r.status == "PRESENT")
        absent = sum(1 for r in rows if r.status == "ABSENT")
        total = present + absent
        pct = round((present / total) * 100.0, 2) if total > 0 else 0.0
        results.append({
            "month": m_start.strftime("%b %Y"),
            "present": present,
            "absent": absent,
            "total": total,
            "percentage": pct,
        })
    return results


def get_class_medium_attendance_summary(db: Session, target_date: Optional[date] = None) -> list[dict]:
    classes = db.query(ClassRoom).order_by(ClassRoom.grade_level).all()
    threshold = get_min_attendance_threshold(db)
    summary = []
    for cls in classes:
        for med in ("Kannada", "English"):
            students = (
                db.query(Student)
                .filter(
                    Student.class_id == cls.id,
                    Student.medium == med,
                    Student.status == "APPROVED",
                )
                .all()
            )
            total_students = len(students)
            att_q = db.query(Attendance).filter(
                Attendance.class_id == cls.id,
                Attendance.medium == med,
                Attendance.status.in_(["PRESENT", "ABSENT"]),
            )
            if target_date:
                att_q = att_q.filter(Attendance.attendance_date == target_date)
            rows = att_q.all()
            present = sum(1 for r in rows if r.status == "PRESENT")
            absent = sum(1 for r in rows if r.status == "ABSENT")
            total_marks = present + absent
            pct = round((present / total_marks) * 100.0, 2) if total_marks > 0 else 0.0

            below_75 = 0
            for st in students:
                st_sum = compute_student_attendance_summary(db, st, threshold=threshold)
                if st_sum["is_below_75"]:
                    below_75 += 1

            summary.append({
                "class_id": cls.id,
                "grade_level": cls.grade_level,
                "class_name": cls.name,
                "medium": med,
                "total_students": total_students,
                "present_count": present,
                "absent_count": absent,
                "attendance_percentage": pct,
                "below_75_count": below_75,
            })
    return summary

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    AcademicYear,
    Announcement,
    ClassRoom,
    SiteSetting,
    Student,
    StudentAdmissionHistory,
)
from app.schemas import StudentRegistrationConfirmation, StudentRegistrationRequest
from app.security import get_client_ip, log_security_event, utcnow
from app.services.auth_service import ensure_student_login_account, generate_next_student_id

router = APIRouter(prefix="/api/public", tags=["Public"])


@router.get("/info")
def get_public_info(db: Session = Depends(get_db)):
    settings_rows = db.query(SiteSetting).all()
    cfg = {r.key: r.value for r in settings_rows}
    classes = db.query(ClassRoom).filter(ClassRoom.is_active.is_(True)).order_by(ClassRoom.grade_level).all()
    years = db.query(AcademicYear).filter(AcademicYear.is_active.is_(True)).order_by(AcademicYear.is_current.desc(), AcademicYear.name.desc()).all()

    return {
        "brand_name": cfg.get("brand_name", "JNANASIRI"),
        "tagline": cfg.get("tagline", "Quality Education – Bright Future"),
        "teaching_experience": cfg.get("teaching_experience", "10+ Years of Experience"),
        "contact_phone": cfg.get("contact_phone", ""),
        "contact_email": cfg.get("contact_email", ""),
        "address": cfg.get("address", ""),
        "min_attendance_percentage": float(cfg.get("min_attendance_percentage", "75")),
        "classes": [
            {
                "id": c.id,
                "code": c.code,
                "name": c.name,
                "grade_level": c.grade_level,
            }
            for c in classes
        ],
        "mediums": ["Kannada", "English"],
        "academic_years": [
            {"id": y.id, "name": y.name, "is_current": y.is_current}
            for y in years
        ],
    }


@router.get("/announcements")
def get_public_announcements(db: Session = Depends(get_db)):
    items = (
        db.query(Announcement)
        .filter(Announcement.is_published.is_(True), Announcement.target_role == "ALL")
        .order_by(Announcement.created_at.desc())
        .limit(5)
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


@router.post("/register-student", response_model=StudentRegistrationConfirmation, status_code=201)
def register_student(
    payload: StudentRegistrationRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    classroom = db.query(ClassRoom).filter(ClassRoom.grade_level == payload.class_grade).first()
    if not classroom or not classroom.is_active:
        raise HTTPException(status_code=400, detail="Selected class is not currently open for registration.")

    if payload.academic_year_id:
        year = db.query(AcademicYear).filter(AcademicYear.id == payload.academic_year_id, AcademicYear.is_active.is_(True)).first()
    else:
        year = db.query(AcademicYear).filter(AcademicYear.is_current.is_(True)).first()
    if not year:
        raise HTTPException(status_code=400, detail="Active academic year not found.")

    clean_name = " ".join(payload.full_name.strip().split())

    # Prevent duplicate registrations (same normalized name + DOB + parent mobile + academic year)
    dup = (
        db.query(Student)
        .filter(
            func.lower(Student.full_name) == clean_name.lower(),
            Student.date_of_birth == payload.date_of_birth,
            Student.parent_mobile == payload.parent_mobile,
            Student.academic_year_id == year.id,
            Student.status != "REJECTED",
        )
        .first()
    )
    if dup:
        raise HTTPException(
            status_code=409,
            detail="A registration with the same student name, date of birth, and parent mobile already exists for this academic year.",
        )

    student_id = generate_next_student_id(db)
    student = Student(
        student_id=student_id,
        full_name=clean_name,
        date_of_birth=payload.date_of_birth,
        gender=payload.gender,
        parent_name=payload.parent_name.strip(),
        parent_mobile=payload.parent_mobile,
        address=payload.address.strip(),
        class_id=classroom.id,
        medium=payload.medium,
        school_name=payload.school_name.strip(),
        academic_year_id=year.id,
        emergency_contact=payload.emergency_contact,
        parent_consent=True,
        consent_timestamp=utcnow(),
        status="PENDING",
    )
    db.add(student)
    db.flush()

    db.add(
        StudentAdmissionHistory(
            student_id_fk=student.id,
            action="REGISTERED",
            notes=f"Self-registered for {classroom.name} ({payload.medium} Medium), Academic Year {year.name}.",
        )
    )
    # Automatically create student login account using Argon2id-hashed DOB (DD-MM-YYYY)
    student, _ = ensure_student_login_account(
        db,
        student,
        action_label="ACCOUNT_CREATED",
        commit=False,
    )
    log_security_event(
        db,
        "STUDENT_REGISTERED",
        f"New student registration {student_id} ({clean_name}) for {classroom.name} {payload.medium} (login account ready)",
        target_type="student",
        target_id=student_id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(student)

    return StudentRegistrationConfirmation(
        student_id=student.student_id,
        full_name=student.full_name,
        class_name=classroom.name,
        medium=student.medium,
        academic_year=year.name,
        status=student.status,
        message=(
            "Registration complete! Your student login account has been created automatically. "
            "Sign in on the Student Login page using your registered Full Name as Username "
            "and your Date of Birth in DD-MM-YYYY format as Password."
        ),
    )

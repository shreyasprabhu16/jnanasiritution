from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    AcademicYear,
    Announcement,
    Attendance,
    AttendanceAuditLog,
    ClassRoom,
    Holiday,
    MaterialAccessLog,
    RolePermission,
    SecurityAuditLog,
    SiteSetting,
    Student,
    StudentAdmissionHistory,
    StudyMaterial,
    Subject,
    Teacher,
    TeacherClassAssignment,
    User,
    UserSession,
)
from app.schemas import (
    AcademicYearCreateRequest,
    AnnouncementCreateRequest,
    HolidayCreateRequest,
    MaterialUpdateRequest,
    RolePermissionUpdateRequest,
    SiteSettingUpdateRequest,
    StudentAdminCreateRequest,
    StudentRejectRequest,
    StudentUpdateRequest,
    SubjectCreateRequest,
    TeacherCreateRequest,
    TeacherPasswordResetRequest,
    TeacherUpdateRequest,
)
from app.security import (
    get_client_ip,
    hash_password,
    log_security_event,
    require_roles,
    utcnow,
    validate_password_strength,
    verify_csrf,
)
from app.services.attendance_service import (
    get_below_threshold_students,
    get_class_medium_attendance_summary,
    get_monthly_attendance_trend,
)
from app.services.auth_service import (
    approve_student_and_create_account,
    format_dob_initial_password,
    generate_next_student_id,
    generate_next_teacher_code,
)
from app.services.drive_service import drive_service
from app.services.storage_service import delete_private_file, save_private_pdf

router = APIRouter(prefix="/api/admin", tags=["Admin Control Centre"])


def _serialize_student(db: Session, st: Student) -> dict:
    username = None
    if st.user_id:
        u = db.query(User.username).filter(User.id == st.user_id).first()
        username = u[0] if u else None
    cls = db.query(ClassRoom).filter(ClassRoom.id == st.class_id).first()
    yr = db.query(AcademicYear).filter(AcademicYear.id == st.academic_year_id).first()
    return {
        "id": st.id,
        "student_id": st.student_id,
        "full_name": st.full_name,
        "username": username,
        "date_of_birth": st.date_of_birth,
        "gender": st.gender,
        "parent_name": st.parent_name,
        "parent_mobile": st.parent_mobile,
        "address": st.address,
        "class_id": st.class_id,
        "class_name": cls.name if cls else "",
        "grade_level": cls.grade_level if cls else 0,
        "medium": st.medium,
        "school_name": st.school_name,
        "academic_year_id": st.academic_year_id,
        "academic_year_name": yr.name if yr else "",
        "emergency_contact": st.emergency_contact,
        "parent_consent": st.parent_consent,
        "status": st.status,
        "rejection_reason": st.rejection_reason,
        "approved_at": st.approved_at,
        "created_at": st.created_at,
    }


def _serialize_teacher(db: Session, t: Teacher) -> dict:
    u = db.query(User).filter(User.id == t.user_id).first()
    assigned = []
    for a in t.assignments:
        cls = db.query(ClassRoom).filter(ClassRoom.id == a.class_id).first()
        if cls:
            assigned.append({
                "class_id": cls.id,
                "grade_level": cls.grade_level,
                "class_name": cls.name,
                "medium": a.medium,
            })
    return {
        "id": t.id,
        "teacher_code": t.teacher_code,
        "username": u.username if u else "",
        "full_name": t.full_name,
        "mobile_number": t.mobile_number,
        "email": t.email,
        "status": t.status,
        "must_change_password": u.must_change_password if u else False,
        "assigned_classes": assigned,
        "last_login_at": u.last_login_at if u else None,
        "created_at": t.created_at,
    }


# ---------------------------------------------------------------------------
# Dashboard Metrics & Charts
# ---------------------------------------------------------------------------
@router.get("/dashboard")
def get_admin_dashboard(
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    today = date.today()
    classes = {c.grade_level: c for c in db.query(ClassRoom).all()}

    total_students = db.query(Student).filter(Student.status == "APPROVED").count()
    pending_students = db.query(Student).filter(Student.status == "PENDING").count()

    c8 = db.query(Student).filter(Student.status == "APPROVED", Student.class_id == classes[8].id).count() if 8 in classes else 0
    c9 = db.query(Student).filter(Student.status == "APPROVED", Student.class_id == classes[9].id).count() if 9 in classes else 0
    c10 = db.query(Student).filter(Student.status == "APPROVED", Student.class_id == classes[10].id).count() if 10 in classes else 0

    kannada_students = db.query(Student).filter(Student.status == "APPROVED", Student.medium == "Kannada").count()
    english_students = db.query(Student).filter(Student.status == "APPROVED", Student.medium == "English").count()
    total_teachers = db.query(Teacher).filter(Teacher.status == "ACTIVE").count()

    today_att = db.query(Attendance).filter(Attendance.attendance_date == today).all()
    today_present = sum(1 for a in today_att if a.status == "PRESENT")
    today_absent = sum(1 for a in today_att if a.status == "ABSENT")

    below_75 = get_below_threshold_students(db)
    monthly_trend = get_monthly_attendance_trend(db, months=6)
    class_summary = get_class_medium_attendance_summary(db)

    return {
        "metrics": {
            "total_registered_students": total_students,
            "pending_registrations": pending_students,
            "class_8_students": c8,
            "class_9_students": c9,
            "class_10_students": c10,
            "kannada_medium_students": kannada_students,
            "english_medium_students": english_students,
            "total_teachers": total_teachers,
            "today_present": today_present,
            "today_absent": today_absent,
            "below_75_count": len(below_75),
        },
        "monthly_trend": monthly_trend,
        "class_medium_summary": class_summary,
        "below_75_students": below_75[:10],
        "drive_status": {
            "configured": drive_service.get_admin_status()["configured"],
            "auth_mode": drive_service.get_admin_status()["auth_mode"],
        },
    }


# ---------------------------------------------------------------------------
# Student Management (Permissions 1–4)
# ---------------------------------------------------------------------------
@router.get("/students")
def list_students(
    status_filter: Optional[str] = Query(None, alias="status"),
    class_grade: Optional[int] = Query(None),
    medium: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    q = db.query(Student).join(ClassRoom, Student.class_id == ClassRoom.id)
    if status_filter:
        q = q.filter(Student.status == status_filter)
    if class_grade:
        q = q.filter(ClassRoom.grade_level == class_grade)
    if medium:
        q = q.filter(Student.medium == medium)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter((Student.full_name.ilike(like)) | (Student.student_id.ilike(like)) | (Student.parent_mobile.ilike(like)))
    rows = q.order_by(Student.created_at.desc()).all()
    return [_serialize_student(db, st) for st in rows]


@router.post("/students", status_code=201)
def admin_add_student(
    payload: StudentAdminCreateRequest,
    request: Request,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    cls = db.query(ClassRoom).filter(ClassRoom.grade_level == payload.class_grade).first()
    if not cls:
        raise HTTPException(status_code=400, detail="Invalid class.")
    yr = (
        db.query(AcademicYear).filter(AcademicYear.id == payload.academic_year_id).first()
        if payload.academic_year_id
        else db.query(AcademicYear).filter(AcademicYear.is_current.is_(True)).first()
    )
    if not yr:
        raise HTTPException(status_code=400, detail="Academic year not found.")

    sid = generate_next_student_id(db)
    st = Student(
        student_id=sid,
        full_name=" ".join(payload.full_name.strip().split()),
        date_of_birth=payload.date_of_birth,
        gender=payload.gender,
        parent_name=payload.parent_name.strip(),
        parent_mobile=payload.parent_mobile,
        address=payload.address.strip(),
        class_id=cls.id,
        medium=payload.medium,
        school_name=payload.school_name.strip(),
        academic_year_id=yr.id,
        emergency_contact=payload.emergency_contact,
        parent_consent=payload.parent_consent,
        consent_timestamp=utcnow(),
        status="PENDING",
    )
    db.add(st)
    db.flush()
    db.add(StudentAdmissionHistory(student_id_fk=st.id, action="REGISTERED", notes="Added by Admin", performed_by_id=admin.id))

    if payload.auto_approve:
        st, username = approve_student_and_create_account(db, st, admin)
        return {
            "student": _serialize_student(db, st),
            "generated_username": username,
            "message": "Student added and approved. Initial password is the student's DOB (DDMMYYYY) and must be changed on first login.",
        }
    db.commit()
    return {"student": _serialize_student(db, st), "message": "Student added as pending approval."}


@router.post("/students/{student_code}/approve")
def approve_student(
    student_code: str,
    request: Request,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    st = db.query(Student).filter(Student.student_id == student_code).first()
    if not st:
        raise HTTPException(status_code=404, detail="Student not found.")
    st, username = approve_student_and_create_account(db, st, admin)
    return {
        "student": _serialize_student(db, st),
        "generated_username": username,
        "message": f"Student {st.student_id} approved. Login with Full Name or username '{username}' and Date of Birth (DD-MM-YYYY).",
    }


@router.post("/students/{student_code}/reject")
def reject_student(
    student_code: str,
    payload: StudentRejectRequest,
    request: Request,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    st = db.query(Student).filter(Student.student_id == student_code).first()
    if not st:
        raise HTTPException(status_code=404, detail="Student not found.")
    st.status = "REJECTED"
    st.rejection_reason = payload.reason.strip()
    if st.user_id:
        db.query(User).filter(User.id == st.user_id).update({"is_active": False})
        db.query(UserSession).filter(UserSession.user_id == st.user_id).update({"is_revoked": True})
    db.add(StudentAdmissionHistory(student_id_fk=st.id, action="REJECTED", notes=payload.reason, performed_by_id=admin.id))
    log_security_event(db, "STUDENT_REJECTED", f"Rejected student {st.student_id}: {payload.reason}", actor=admin, target_type="student", target_id=st.student_id, ip_address=get_client_ip(request))
    db.commit()
    return {"message": f"Student {st.student_id} rejected."}


@router.put("/students/{student_code}")
def update_student(
    student_code: str,
    payload: StudentUpdateRequest,
    request: Request,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    st = db.query(Student).filter(Student.student_id == student_code).first()
    if not st:
        raise HTTPException(status_code=404, detail="Student not found.")

    updates = payload.model_dump(exclude_unset=True)
    if "class_grade" in updates:
        grade = updates.pop("class_grade")
        cls = db.query(ClassRoom).filter(ClassRoom.grade_level == grade).first()
        if cls:
            st.class_id = cls.id

    for field, val in updates.items():
        setattr(st, field, val)

    # Immediately revoke access if disabled
    if payload.status == "DISABLED" and st.user_id:
        db.query(User).filter(User.id == st.user_id).update({"is_active": False})
        db.query(UserSession).filter(UserSession.user_id == st.user_id).update({"is_revoked": True})
    elif payload.status == "APPROVED" and st.user_id:
        db.query(User).filter(User.id == st.user_id).update({"is_active": True})

    db.add(StudentAdmissionHistory(student_id_fk=st.id, action="UPDATED", notes="Record updated by Admin", performed_by_id=admin.id))
    log_security_event(db, "STUDENT_UPDATED", f"Updated student {st.student_id}", actor=admin, target_type="student", target_id=st.student_id, ip_address=get_client_ip(request))
    db.commit()
    return _serialize_student(db, st)


@router.post("/students/{student_code}/reset-password")
def reset_student_password_to_dob(
    student_code: str,
    request: Request,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    st = db.query(Student).filter(Student.student_id == student_code).first()
    if not st or not st.user_id:
        raise HTTPException(status_code=404, detail="Approved student account not found.")
    user = db.query(User).filter(User.id == st.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Linked user not found.")

    dob_pw = format_dob_initial_password(st.date_of_birth)
    user.password_hash = hash_password(dob_pw)
    del dob_pw
    user.must_change_password = True
    user.failed_login_attempts = 0
    user.locked_until = None
    user.is_active = True
    db.query(UserSession).filter(UserSession.user_id == user.id).update({"is_revoked": True})
    db.add(StudentAdmissionHistory(student_id_fk=st.id, action="PASSWORD_RESET", notes="Password reset by Admin to DOB (forced change on next login)", performed_by_id=admin.id))
    log_security_event(db, "STUDENT_PASSWORD_RESET", f"Admin reset password for student {st.student_id}", actor=admin, target_type="student", target_id=st.student_id, ip_address=get_client_ip(request))
    db.commit()
    return {"message": f"Password for {st.student_id} has been reset to Date of Birth (DD-MM-YYYY)."}


@router.delete("/students/{student_code}")
def delete_student(
    student_code: str,
    request: Request,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    st = db.query(Student).filter(Student.student_id == student_code).first()
    if not st:
        raise HTTPException(status_code=404, detail="Student not found.")
    linked_user_id = st.user_id
    name = st.full_name
    db.delete(st)
    db.flush()
    if linked_user_id:
        u = db.query(User).filter(User.id == linked_user_id).first()
        if u:
            db.delete(u)
    log_security_event(db, "STUDENT_DELETED", f"Deleted student record {student_code} ({name})", severity="WARNING", actor=admin, target_type="student", target_id=student_code, ip_address=get_client_ip(request))
    db.commit()
    return {"message": f"Student {student_code} deleted."}


# ---------------------------------------------------------------------------
# Teacher Account Management (Permissions 5–8)
# ---------------------------------------------------------------------------
@router.get("/teachers")
def list_teachers(
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    rows = db.query(Teacher).order_by(Teacher.created_at.desc()).all()
    return [_serialize_teacher(db, t) for t in rows]


@router.post("/teachers", status_code=201)
def create_teacher(
    payload: TeacherCreateRequest,
    request: Request,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    username = payload.username.strip().lower()
    if db.query(User.id).filter(User.username == username).first():
        raise HTTPException(status_code=409, detail="Username already exists.")

    validate_password_strength(payload.password, forbidden_substrings=[username])
    user = User(
        username=username,
        password_hash=hash_password(payload.password),
        role="TEACHER",
        full_name=payload.full_name.strip(),
        email=payload.email.strip() if payload.email else None,
        is_active=(payload.status == "ACTIVE"),
        must_change_password=True,  # Force password change on first login!
    )
    db.add(user)
    db.flush()

    teacher = Teacher(
        teacher_code=generate_next_teacher_code(db),
        user_id=user.id,
        full_name=payload.full_name.strip(),
        mobile_number=payload.mobile_number.strip(),
        email=payload.email.strip() if payload.email else None,
        status=payload.status,
        created_by_id=admin.id,
    )
    db.add(teacher)
    db.flush()

    for asg in payload.assigned_classes:
        cls = db.query(ClassRoom).filter(ClassRoom.grade_level == asg.class_grade).first()
        if cls:
            db.add(TeacherClassAssignment(teacher_id=teacher.id, class_id=cls.id, medium=asg.medium))

    log_security_event(
        db,
        "TEACHER_CREATED",
        f"Created teacher account '{teacher.teacher_code}' ({username})",
        actor=admin,
        target_type="teacher",
        target_id=teacher.teacher_code,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(teacher)
    return _serialize_teacher(db, teacher)


@router.put("/teachers/{teacher_code}")
def update_teacher(
    teacher_code: str,
    payload: TeacherUpdateRequest,
    request: Request,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    teacher = db.query(Teacher).filter(Teacher.teacher_code == teacher_code).first()
    if not teacher:
        raise HTTPException(status_code=404, detail="Teacher not found.")
    user = db.query(User).filter(User.id == teacher.user_id).first()

    if payload.full_name is not None:
        teacher.full_name = payload.full_name.strip()
        if user:
            user.full_name = teacher.full_name
    if payload.mobile_number is not None:
        teacher.mobile_number = payload.mobile_number.strip()
    if payload.email is not None:
        teacher.email = payload.email.strip() or None
        if user:
            user.email = teacher.email
    if payload.status is not None:
        teacher.status = payload.status
        if user:
            user.is_active = payload.status == "ACTIVE"
            if payload.status == "DISABLED":
                db.query(UserSession).filter(UserSession.user_id == user.id).update({"is_revoked": True})

    if payload.assigned_classes is not None:
        db.query(TeacherClassAssignment).filter(TeacherClassAssignment.teacher_id == teacher.id).delete()
        seen = set()
        for asg in payload.assigned_classes:
            key = (asg.class_grade, asg.medium)
            if key in seen:
                continue
            seen.add(key)
            cls = db.query(ClassRoom).filter(ClassRoom.grade_level == asg.class_grade).first()
            if cls:
                db.add(TeacherClassAssignment(teacher_id=teacher.id, class_id=cls.id, medium=asg.medium))

    log_security_event(db, "TEACHER_UPDATED", f"Updated teacher {teacher.teacher_code} (status={teacher.status})", actor=admin, target_type="teacher", target_id=teacher.teacher_code, ip_address=get_client_ip(request))
    db.commit()
    db.refresh(teacher)
    return _serialize_teacher(db, teacher)


@router.post("/teachers/{teacher_code}/reset-password")
def reset_teacher_password(
    teacher_code: str,
    payload: TeacherPasswordResetRequest,
    request: Request,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    teacher = db.query(Teacher).filter(Teacher.teacher_code == teacher_code).first()
    if not teacher:
        raise HTTPException(status_code=404, detail="Teacher not found.")
    user = db.query(User).filter(User.id == teacher.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Linked user not found.")

    validate_password_strength(payload.new_password, forbidden_substrings=[user.username])
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = True
    user.failed_login_attempts = 0
    user.locked_until = None
    db.query(UserSession).filter(UserSession.user_id == user.id).update({"is_revoked": True})
    log_security_event(db, "TEACHER_PASSWORD_RESET", f"Admin reset password for teacher {teacher.teacher_code}", severity="WARNING", actor=admin, target_type="teacher", target_id=teacher.teacher_code, ip_address=get_client_ip(request))
    db.commit()
    return {"message": f"Password reset for {teacher.teacher_code}. Teacher must change it on next login."}


# ---------------------------------------------------------------------------
# Classes, Subjects, Academic Years & Holidays (Permissions 9–10)
# ---------------------------------------------------------------------------
@router.get("/classes")
def list_classes(admin: User = Depends(require_roles("ADMIN")), db: Session = Depends(get_db)):
    return db.query(ClassRoom).order_by(ClassRoom.grade_level).all()


@router.get("/subjects")
def list_subjects(
    class_grade: Optional[int] = Query(None),
    medium: Optional[str] = Query(None),
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    q = db.query(Subject).join(ClassRoom, Subject.class_id == ClassRoom.id)
    if class_grade:
        q = q.filter(ClassRoom.grade_level == class_grade)
    if medium:
        q = q.filter(Subject.medium == medium)
    rows = q.order_by(ClassRoom.grade_level, Subject.medium, Subject.name).all()
    return [
        {
            "id": s.id,
            "name": s.name,
            "code": s.code,
            "grade_level": s.classroom.grade_level,
            "class_name": s.classroom.name,
            "medium": s.medium,
            "is_active": s.is_active,
        }
        for s in rows
    ]


@router.post("/subjects", status_code=201)
def create_subject(
    payload: SubjectCreateRequest,
    request: Request,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    cls = db.query(ClassRoom).filter(ClassRoom.grade_level == payload.class_grade).first()
    if not cls:
        raise HTTPException(status_code=404, detail="Class not found.")
    s = Subject(class_id=cls.id, medium=payload.medium, name=payload.name.strip(), code=payload.code.strip().upper())
    db.add(s)
    db.commit()
    return {"id": s.id, "message": "Subject created."}


@router.get("/academic-years")
def list_academic_years(admin: User = Depends(require_roles("ADMIN")), db: Session = Depends(get_db)):
    return db.query(AcademicYear).order_by(AcademicYear.is_current.desc(), AcademicYear.name.desc()).all()


@router.post("/academic-years", status_code=201)
def create_academic_year(
    payload: AcademicYearCreateRequest,
    request: Request,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    if payload.is_current:
        db.query(AcademicYear).update({"is_current": False})
    yr = AcademicYear(name=payload.name.strip(), start_date=payload.start_date, end_date=payload.end_date, is_current=payload.is_current)
    db.add(yr)
    db.commit()
    return {"id": yr.id, "message": "Academic year saved."}


@router.get("/holidays")
def list_holidays(admin: User = Depends(require_roles("ADMIN")), db: Session = Depends(get_db)):
    return db.query(Holiday).order_by(Holiday.holiday_date.desc()).all()


@router.post("/holidays", status_code=201)
def create_holiday(
    payload: HolidayCreateRequest,
    request: Request,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    yr = db.query(AcademicYear).filter(AcademicYear.is_current.is_(True)).first()
    if not yr:
        raise HTTPException(status_code=400, detail="No active academic year.")
    cls_id = None
    if payload.class_grade:
        cls = db.query(ClassRoom).filter(ClassRoom.grade_level == payload.class_grade).first()
        cls_id = cls.id if cls else None
    h = Holiday(
        holiday_date=payload.holiday_date,
        title=payload.title.strip(),
        class_id=cls_id,
        medium=payload.medium,
        academic_year_id=yr.id,
        created_by_id=admin.id,
    )
    db.add(h)
    db.commit()
    return {"id": h.id, "message": "Holiday added."}


# ---------------------------------------------------------------------------
# View All Attendance & Audit (Permission 11)
# ---------------------------------------------------------------------------
@router.get("/attendance")
def view_all_attendance(
    class_grade: Optional[int] = Query(None),
    medium: Optional[str] = Query(None),
    attendance_date: Optional[date] = Query(None),
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    q = (
        db.query(Attendance, Student, ClassRoom)
        .join(Student, Attendance.student_id_fk == Student.id)
        .join(ClassRoom, Attendance.class_id == ClassRoom.id)
    )
    if class_grade:
        q = q.filter(ClassRoom.grade_level == class_grade)
    if medium:
        q = q.filter(Attendance.medium == medium)
    if attendance_date:
        q = q.filter(Attendance.attendance_date == attendance_date)
    rows = q.order_by(Attendance.attendance_date.desc(), Student.full_name).limit(300).all()
    return [
        {
            "id": a.id,
            "student_id": s.student_id,
            "student_name": s.full_name,
            "class_name": c.name,
            "medium": a.medium,
            "attendance_date": a.attendance_date,
            "status": a.status,
            "remarks": a.remarks,
        }
        for a, s, c in rows
    ]


# ---------------------------------------------------------------------------
# Study Materials & Google Drive Integration (Permissions 13–14)
# ---------------------------------------------------------------------------
@router.get("/materials")
def list_admin_materials(
    medium: Optional[str] = Query(None),
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    q = db.query(StudyMaterial, Subject.name).join(Subject, StudyMaterial.subject_id == Subject.id)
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
async def upload_study_material_admin(
    request: Request,
    title: str = Form(...),
    medium: str = Form(...),
    subject_id: int = Form(...),
    category: str = Form("Chapter-wise Notes"),
    chapter_name: str = Form(""),
    description: str = Form(""),
    is_published: bool = Form(True),
    file: UploadFile = File(...),
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    if medium not in ("Kannada", "English"):
        raise HTTPException(status_code=400, detail="Medium must be Kannada or English.")
    cls_10 = db.query(ClassRoom).filter(ClassRoom.grade_level == 10).first()
    subject = db.query(Subject).filter(Subject.id == subject_id, Subject.class_id == cls_10.id, Subject.medium == medium).first()
    if not subject:
        raise HTTPException(status_code=400, detail="Subject must belong to 10th Standard and chosen medium.")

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
        uploaded_by_id=admin.id,
    )
    db.add(mat)
    db.flush()
    db.add(MaterialAccessLog(material_id=mat.id, user_id=admin.id, action="UPLOAD", ip_address=get_client_ip(request), details=f"Admin uploaded '{mat.title}' ({medium})"))
    db.commit()
    return {"id": mat.public_id, "message": "10th Standard study material uploaded securely."}


@router.patch("/materials/{material_public_id}")
def update_admin_material(
    material_public_id: str,
    payload: MaterialUpdateRequest,
    request: Request,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    mat = db.query(StudyMaterial).filter(StudyMaterial.public_id == material_public_id).first()
    if not mat:
        raise HTTPException(status_code=404, detail="Study material not found.")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(mat, field, val)
    db.commit()
    return {"message": "Material updated."}


@router.delete("/materials/{material_public_id}")
def delete_admin_material(
    material_public_id: str,
    request: Request,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    mat = db.query(StudyMaterial).filter(StudyMaterial.public_id == material_public_id).first()
    if not mat:
        raise HTTPException(status_code=404, detail="Study material not found.")
    if mat.source_type == "LOCAL":
        delete_private_file(mat.storage_key)
    db.delete(mat)
    db.commit()
    return {"message": "Study material deleted."}


@router.get("/drive/status")
def get_drive_status(admin: User = Depends(require_roles("ADMIN"))):
    return drive_service.get_admin_status()


@router.post("/drive/test")
def test_drive_connection(request: Request, admin: User = Depends(require_roles("ADMIN"))):
    verify_csrf(request)
    return drive_service.test_connection()


@router.post("/drive/sync")
def sync_drive_materials(
    request: Request,
    medium: str = Query("English"),
    subject_id: Optional[int] = Query(None),
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    if medium not in ("Kannada", "English"):
        raise HTTPException(status_code=400, detail="Invalid medium.")
    cls_10 = db.query(ClassRoom).filter(ClassRoom.grade_level == 10).first()
    if not cls_10:
        raise HTTPException(status_code=400, detail="10th Standard class not found.")

    subject = (
        db.query(Subject).filter(Subject.id == subject_id, Subject.class_id == cls_10.id, Subject.medium == medium).first()
        if subject_id
        else db.query(Subject).filter(Subject.class_id == cls_10.id, Subject.medium == medium).first()
    )
    if not subject:
        raise HTTPException(status_code=400, detail="No subject found for sync.")

    files = drive_service.list_pdfs_in_folder()
    imported = 0
    for f in files:
        exists = db.query(StudyMaterial.id).filter(StudyMaterial.drive_file_id == f["file_id"]).first()
        if exists:
            continue
        title = f["name"].rsplit(".", 1)[0].replace("_", " ").replace("-", " ").strip()
        subfolder = (f.get("subfolder") or "").lower()
        target_medium = "Kannada" if "kannada" in subfolder else ("English" if "english" in subfolder else medium)
        db.add(
            StudyMaterial(
                title=title[:220],
                description=f"Imported from private repository ({target_medium} Medium).",
                class_id=cls_10.id,
                medium=target_medium,
                subject_id=subject.id,
                category="Chapter-wise Notes",
                chapter_name=f.get("subfolder") or None,
                source_type="GOOGLE_DRIVE",
                drive_file_id=f["file_id"],
                mime_type="application/pdf",
                file_size_bytes=f.get("size"),
                is_published=True,
                uploaded_by_id=admin.id,
            )
        )
        imported += 1

    log_security_event(db, "DRIVE_SYNC", f"Synced private Google Drive folder: {imported} new PDF(s) registered.", actor=admin, ip_address=get_client_ip(request))
    db.commit()
    return {"imported": imported, "total_discovered": len(files), "message": f"Synced {imported} new material(s)."}


# ---------------------------------------------------------------------------
# Announcements, Settings, Permissions & Logs (Permissions 15–18)
# ---------------------------------------------------------------------------
@router.get("/announcements")
def list_announcements(admin: User = Depends(require_roles("ADMIN")), db: Session = Depends(get_db)):
    rows = db.query(Announcement).order_by(Announcement.created_at.desc()).all()
    return rows


@router.post("/announcements", status_code=201)
def create_announcement(
    payload: AnnouncementCreateRequest,
    request: Request,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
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
        created_by_id=admin.id,
    )
    db.add(ann)
    db.commit()
    return {"id": ann.id, "message": "Announcement created."}


@router.delete("/announcements/{ann_id}")
def delete_announcement(
    ann_id: int,
    request: Request,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    ann = db.query(Announcement).filter(Announcement.id == ann_id).first()
    if not ann:
        raise HTTPException(status_code=404, detail="Announcement not found.")
    db.delete(ann)
    db.commit()
    return {"message": "Announcement deleted."}


@router.get("/settings")
def list_settings(admin: User = Depends(require_roles("ADMIN")), db: Session = Depends(get_db)):
    return db.query(SiteSetting).order_by(SiteSetting.key).all()


@router.put("/settings/{key}")
def update_setting(
    key: str,
    payload: SiteSettingUpdateRequest,
    request: Request,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    setting = db.query(SiteSetting).filter(SiteSetting.key == key).first()
    if not setting:
        setting = SiteSetting(key=key, value=payload.value, description=payload.description, updated_by_id=admin.id)
        db.add(setting)
    else:
        setting.value = payload.value
        if payload.description is not None:
            setting.description = payload.description
        setting.updated_by_id = admin.id
    log_security_event(db, "SETTING_UPDATED", f"Updated site setting '{key}'", actor=admin, ip_address=get_client_ip(request))
    db.commit()
    return {"message": "Setting updated."}


@router.get("/permissions")
def list_permissions(admin: User = Depends(require_roles("ADMIN")), db: Session = Depends(get_db)):
    return db.query(RolePermission).order_by(RolePermission.role, RolePermission.permission_key).all()


@router.put("/permissions/{perm_id}")
def update_permission(
    perm_id: int,
    payload: RolePermissionUpdateRequest,
    request: Request,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    perm = db.query(RolePermission).filter(RolePermission.id == perm_id).first()
    if not perm:
        raise HTTPException(status_code=404, detail="Permission not found.")
    perm.is_allowed = payload.is_allowed
    log_security_event(db, "PERMISSION_UPDATED", f"Set {perm.role}:{perm.permission_key} = {payload.is_allowed}", actor=admin, ip_address=get_client_ip(request))
    db.commit()
    return {"message": "Permission updated."}


@router.get("/logs")
def get_security_and_activity_logs(
    limit: int = Query(100, ge=1, le=500),
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    sec = db.query(SecurityAuditLog).order_by(SecurityAuditLog.created_at.desc()).limit(limit).all()
    att = db.query(AttendanceAuditLog).order_by(AttendanceAuditLog.changed_at.desc()).limit(50).all()
    mat = db.query(MaterialAccessLog).order_by(MaterialAccessLog.accessed_at.desc()).limit(50).all()
    return {
        "security_logs": [
            {
                "id": l.id,
                "event_type": l.event_type,
                "severity": l.severity,
                "actor_username": l.actor_username,
                "actor_role": l.actor_role,
                "ip_address": l.ip_address,
                "summary": l.summary,
                "created_at": l.created_at,
            }
            for l in sec
        ],
        "attendance_audit_logs": [
            {
                "id": l.id,
                "attendance_date": l.attendance_date,
                "action": l.action,
                "old_status": l.old_status,
                "new_status": l.new_status,
                "reason": l.reason,
                "changed_at": l.changed_at,
            }
            for l in att
        ],
        "material_access_logs": [
            {
                "id": l.id,
                "student_code": l.student_code,
                "action": l.action,
                "ip_address": l.ip_address,
                "details": l.details,
                "accessed_at": l.accessed_at,
            }
            for l in mat
        ],
    }

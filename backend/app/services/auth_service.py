from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    AcademicYear,
    ClassRoom,
    PasswordResetToken,
    Student,
    StudentAdmissionHistory,
    Teacher,
    User,
)
from app.security import (
    generate_secure_token,
    hash_password,
    hash_token,
    log_security_event,
    utcnow,
    verify_password,
)

settings = get_settings()


def generate_next_student_id(db: Session) -> str:
    """Generates unique sequential student ID like JN1001, JN1002, ..."""
    existing = db.query(Student.student_id).all()
    max_num = 1000
    for (sid,) in existing:
        if sid and sid.upper().startswith("JN"):
            suffix = sid[2:]
            if suffix.isdigit():
                max_num = max(max_num, int(suffix))
    return f"JN{max_num + 1}"


def generate_next_teacher_code(db: Session) -> str:
    existing = db.query(Teacher.teacher_code).all()
    max_num = 100
    for (code,) in existing:
        if code and code.upper().startswith("TCH"):
            suffix = code[3:]
            if suffix.isdigit():
                max_num = max(max_num, int(suffix))
    return f"TCH{max_num + 1}"


def slugify_name_to_username(full_name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9\s]", "", full_name.strip().lower())
    parts = [p for p in cleaned.split() if p]
    if not parts:
        return "student"
    return ".".join(parts)[:60]


def generate_unique_student_username(db: Session, full_name: str, student_id: str) -> str:
    base = slugify_name_to_username(full_name)
    exists = db.query(User.id).filter(User.username == base).first()
    if not exists:
        return base
    # Collision: append lowercase unique Student ID suffix
    candidate = f"{base}.{student_id.lower()}"
    counter = 1
    while db.query(User.id).filter(User.username == candidate).first():
        counter += 1
        candidate = f"{base}.{student_id.lower()}.{counter}"
    return candidate


def format_dob_initial_password(dob: date) -> str:
    """Student login password format: DD-MM-YYYY (hashed immediately with Argon2id, NEVER stored plaintext)."""
    return dob.strftime("%d-%m-%Y")


def format_dob_legacy_password(dob: date) -> str:
    """Legacy DDMMYYYY format used before DD-MM-YYYY standardization (for seamless migration)."""
    return dob.strftime("%d%m%Y")


def normalize_dob_input(raw: str) -> str | None:
    """Normalizes DD-MM-YYYY (or DD/MM/YYYY / DD.MM.YYYY / DDMMYYYY) into canonical DD-MM-YYYY if valid."""
    cleaned = raw.strip()
    m = re.match(r"^(\d{2})[/\.\-](\d{2})[/\.\-](\d{4})$", cleaned)
    if m:
        dd, mm, yyyy = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        return None
    try:
        return date(yyyy, mm, dd).strftime("%d-%m-%Y")
    except ValueError:
        return None


def ensure_student_login_account(
    db: Session,
    student: Student,
    *,
    performed_by: User | None = None,
    action_label: str = "ACCOUNT_CREATED",
    commit: bool = True,
) -> tuple[Student, str]:
    """
    Idempotently creates the student's login account with Argon2id-hashed DOB (DD-MM-YYYY).
    Never creates duplicate user accounts or overwrites existing custom passwords.
    """
    if student.user_id:
        user = db.query(User).filter(User.id == student.user_id).first()
        if user:
            if student.status == "PENDING":
                student.status = "APPROVED"
                if performed_by:
                    student.approved_by_id = performed_by.id
                    student.approved_at = utcnow()
            if commit:
                db.commit()
                db.refresh(student)
            return student, user.username

    username = generate_unique_student_username(db, student.full_name, student.student_id)
    dob_pw_plain = format_dob_initial_password(student.date_of_birth)
    pw_hash = hash_password(dob_pw_plain)
    del dob_pw_plain

    user = User(
        username=username,
        password_hash=pw_hash,
        role="STUDENT",
        full_name=student.full_name,
        is_active=True,
        must_change_password=False,
    )
    db.add(user)
    db.flush()

    student.user_id = user.id
    student.status = "APPROVED"
    student.rejection_reason = None
    if performed_by:
        student.approved_by_id = performed_by.id
        student.approved_at = utcnow()
    elif not student.approved_at:
        student.approved_at = utcnow()

    db.add(
        StudentAdmissionHistory(
            student_id_fk=student.id,
            action=action_label,
            notes=f"Student login account created (username={username}). Password hashed with Argon2id using DOB (DD-MM-YYYY).",
            performed_by_id=performed_by.id if performed_by else None,
        )
    )
    if performed_by:
        log_security_event(
            db,
            "STUDENT_APPROVED",
            f"Approved student {student.student_id} ({student.full_name}); username={username}",
            actor=performed_by,
            target_type="student",
            target_id=student.student_id,
        )
    if commit:
        db.commit()
        db.refresh(student)
    return student, username


def approve_student_and_create_account(
    db: Session,
    student: Student,
    admin_user: User,
) -> tuple[Student, str]:
    """Approves a student registration and ensures a linked STUDENT login account exists."""
    return ensure_student_login_account(
        db,
        student,
        performed_by=admin_user,
        action_label="APPROVED",
        commit=True,
    )


def _check_user_lock_and_active(db: Session, user: User, student: Student, ip_address: str) -> None:
    if user.locked_until:
        lu = user.locked_until
        if lu.tzinfo is None:
            lu = lu.replace(tzinfo=timezone.utc)
        if lu > utcnow():
            remaining = int((lu - utcnow()).total_seconds() // 60) + 1
            log_security_event(
                db,
                "LOGIN_LOCKED",
                f"Locked student account login attempt for '{user.username}'",
                severity="WARNING",
                actor=user,
                ip_address=ip_address,
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail=f"Account temporarily locked due to multiple failed attempts. Try again in {remaining} minute(s).",
            )
        user.locked_until = None
        user.failed_login_attempts = 0

    if not user.is_active or student.status != "APPROVED":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This student account is disabled. Please contact the administrator.",
        )


def _record_failed_attempt(db: Session, user: User, ip_address: str) -> None:
    user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
    if user.failed_login_attempts >= settings.MAX_FAILED_LOGIN_ATTEMPTS:
        user.locked_until = utcnow() + timedelta(minutes=settings.LOCKOUT_MINUTES)
        sev = "CRITICAL"
        msg = f"Student account '{user.username}' locked for {settings.LOCKOUT_MINUTES} min after {user.failed_login_attempts} failed logins."
    else:
        sev = "WARNING"
        msg = f"Failed student password attempt #{user.failed_login_attempts} for '{user.username}'."
    log_security_event(db, "LOGIN_FAILED", msg, severity=sev, actor=user, ip_address=ip_address)
    db.commit()


def _verify_student_password(user: User, student: Student, raw_password: str, normalized_dob: str | None) -> bool:
    """
    Verifies against Argon2id hash ONLY (never compares plaintext stored DB password).
    Supports DD-MM-YYYY (canonical) and transparently upgrades legacy DDMMYYYY hashes on login.
    """
    if verify_password(raw_password, user.password_hash):
        return True
    if normalized_dob and verify_password(normalized_dob, user.password_hash):
        return True
    # Seamless upgrade for legacy student accounts originally hashed as DDMMYYYY
    if user.password_changed_at is None and normalized_dob:
        compact_dob = normalized_dob.replace("-", "")
        if verify_password(compact_dob, user.password_hash):
            user.password_hash = hash_password(normalized_dob)
            return True
    return False


def authenticate_student_by_name_and_dob(
    db: Session,
    identifier: str,
    password: str,
    ip_address: str,
) -> User:
    """
    Authenticates a Student using:
      - Full Name (e.g., 'Rahul Kumar', case-insensitive, whitespace-normalized), OR
      - Unique generated username (e.g., 'rahul.kumar' / 'rahul.kumar.jn1002'), OR
      - Unique Student ID (e.g., 'JN1001')
    and Date of Birth in DD-MM-YYYY format (or their updated custom password), verified with Argon2id.
    Prevents duplicate-name login conflicts safely.
    """
    clean_input = " ".join(identifier.strip().split())
    lower_input = clean_input.lower()
    raw_pw = password.strip()
    normalized_dob = normalize_dob_input(raw_pw)

    if not clean_input or not raw_pw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please enter your registered Full Name and Date of Birth (DD-MM-YYYY).",
        )

    # 1. Try unique username or Student ID first (resolves duplicate-name conflicts deterministically)
    candidates: list[tuple[User, Student]] = []
    direct_user = db.query(User).filter(User.username == lower_input, User.role == "STUDENT").first()
    if direct_user:
        st = db.query(Student).filter(Student.user_id == direct_user.id).first()
        if st:
            candidates.append((direct_user, st))

    if not candidates:
        by_sid = db.query(Student).filter(Student.student_id.ilike(clean_input)).first()
        if by_sid and by_sid.user_id:
            u = db.query(User).filter(User.id == by_sid.user_id, User.role == "STUDENT").first()
            if u:
                candidates.append((u, by_sid))

    # 2. Match by registered Student Full Name (case-insensitive, collapsed spaces)
    if not candidates:
        matching_students = (
            db.query(Student)
            .filter(Student.status == "APPROVED")
            .order_by(Student.id)
            .all()
        )
        for st in matching_students:
            st_norm_name = " ".join((st.full_name or "").strip().lower().split())
            if st_norm_name == lower_input:
                if not st.user_id:
                    st, _ = ensure_student_login_account(db, st, action_label="AUTO_LINKED", commit=True)
                u = db.query(User).filter(User.id == st.user_id, User.role == "STUDENT").first()
                if u:
                    candidates.append((u, st))

    if not candidates:
        log_security_event(
            db,
            "LOGIN_FAILED",
            f"Failed STUDENT login attempt for unknown name '{lower_input}'",
            severity="WARNING",
            actor_username=lower_input,
            actor_role="STUDENT",
            ip_address=ip_address,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid student name or Date of Birth (use DD-MM-YYYY format).",
        )

    # Single candidate: enforce lockout/active check clearly
    if len(candidates) == 1:
        user, student = candidates[0]
        _check_user_lock_and_active(db, user, student, ip_address)
        if not _verify_student_password(user, student, raw_pw, normalized_dob):
            _record_failed_attempt(db, user, ip_address)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid student name or Date of Birth (use DD-MM-YYYY format).",
            )
        user.failed_login_attempts = 0
        user.locked_until = None
        user.last_login_at = utcnow()
        log_security_event(
            db,
            "LOGIN_SUCCESS",
            f"STUDENT '{user.username}' ({student.student_id}) logged in successfully.",
            actor=user,
            ip_address=ip_address,
        )
        db.commit()
        db.refresh(user)
        return user

    # Multiple students share the exact same Full Name: match uniquely by verified Argon2id hash
    matched: list[tuple[User, Student]] = []
    for user, student in candidates:
        if not user.is_active or student.status != "APPROVED":
            continue
        if user.locked_until:
            lu = user.locked_until
            if lu.tzinfo is None:
                lu = lu.replace(tzinfo=timezone.utc)
            if lu > utcnow():
                continue
        if _verify_student_password(user, student, raw_pw, normalized_dob):
            matched.append((user, student))

    if len(matched) == 0:
        log_security_event(
            db,
            "LOGIN_FAILED",
            f"Failed duplicate-name STUDENT login attempt for '{lower_input}'",
            severity="WARNING",
            actor_username=lower_input,
            actor_role="STUDENT",
            ip_address=ip_address,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid student name or Date of Birth (use DD-MM-YYYY format).",
        )

    if len(matched) > 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Multiple students are registered with this exact name and Date of Birth. "
                "Please sign in using your unique Student ID (e.g., JN1001) or username."
            ),
        )

    user, student = matched[0]
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = utcnow()
    log_security_event(
        db,
        "LOGIN_SUCCESS",
        f"STUDENT '{user.username}' ({student.student_id}) logged in successfully (disambiguated by DOB).",
        actor=user,
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(user)
    return user


def authenticate_user_for_role(
    db: Session,
    username: str,
    password: str,
    expected_role: str,
    ip_address: str,
) -> User:
    normalized_username = username.strip().lower()
    user = (
        db.query(User)
        .filter(
            or_(
                func.lower(User.username) == normalized_username,
                func.lower(User.email) == normalized_username,
            )
        )
        .first()
    )

    # Check if user exists and matches expected role
    if not user or user.role != expected_role:
        log_security_event(
            db,
            "LOGIN_FAILED",
            f"Failed {expected_role} login attempt for '{normalized_username}'",
            severity="WARNING",
            actor_username=normalized_username,
            actor_role=expected_role,
            ip_address=ip_address,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )

    # Check account lockout
    if user.locked_until:
        lu = user.locked_until
        if lu.tzinfo is None:
            lu = lu.replace(tzinfo=timezone.utc)
        if lu > utcnow():
            remaining = int((lu - utcnow()).total_seconds() // 60) + 1
            log_security_event(
                db,
                "LOGIN_LOCKED",
                f"Locked account login attempt for '{user.username}'",
                severity="WARNING",
                actor=user,
                ip_address=ip_address,
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail=f"Account temporarily locked due to multiple failed attempts. Try again in {remaining} minute(s).",
            )
        else:
            user.locked_until = None
            user.failed_login_attempts = 0

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is currently disabled. Please contact the administrator.",
        )

    if expected_role == "TEACHER":
        teacher = db.query(Teacher).filter(Teacher.user_id == user.id).first()
        if not teacher or teacher.status != "ACTIVE":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Teacher account is disabled. Please contact the administrator.",
            )
    elif expected_role == "STUDENT":
        student = db.query(Student).filter(Student.user_id == user.id).first()
        if not student or student.status != "APPROVED":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Student account is not approved or is disabled.",
            )

    if not verify_password(password, user.password_hash):
        user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
        if user.failed_login_attempts >= settings.MAX_FAILED_LOGIN_ATTEMPTS:
            user.locked_until = utcnow() + timedelta(minutes=settings.LOCKOUT_MINUTES)
            sev = "CRITICAL"
            msg = f"Account '{user.username}' locked for {settings.LOCKOUT_MINUTES} min after {user.failed_login_attempts} failed logins."
        else:
            sev = "WARNING"
            msg = f"Failed password attempt #{user.failed_login_attempts} for '{user.username}'."
        log_security_event(db, "LOGIN_FAILED", msg, severity=sev, actor=user, ip_address=ip_address)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )

    # Successful login
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = utcnow()
    log_security_event(
        db,
        "LOGIN_SUCCESS",
        f"{expected_role} user '{user.username}' logged in successfully.",
        actor=user,
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(user)
    return user


def create_password_reset_token(db: Session, user: User) -> str:
    # Invalidate older active tokens
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.status == "ACTIVE",
    ).update({"status": "EXPIRED"})

    raw_token = generate_secure_token(32)
    row = PasswordResetToken(
        token_hash=hash_token(raw_token),
        user_id=user.id,
        requested_by_role=user.role,
        status="ACTIVE",
        expires_at=utcnow() + timedelta(minutes=30),
    )
    db.add(row)
    db.commit()
    return raw_token


def build_user_profile_dict(db: Session, user: User) -> dict:
    data = {
        "public_id": user.public_id,
        "username": user.username,
        "role": user.role,
        "full_name": user.full_name,
        "email": user.email,
        "must_change_password": user.must_change_password,
        "is_active": user.is_active,
        "student_id": None,
        "class_code": None,
        "class_name": None,
        "grade_level": None,
        "medium": None,
        "materials_allowed": False,
        "teacher_code": None,
        "assigned_classes": [],
    }
    if user.role == "STUDENT":
        student = db.query(Student).filter(Student.user_id == user.id).first()
        if student:
            cls = db.query(ClassRoom).filter(ClassRoom.id == student.class_id).first()
            data["student_id"] = student.student_id
            data["medium"] = student.medium
            if cls:
                data["class_code"] = cls.code
                data["class_name"] = cls.name
                data["grade_level"] = cls.grade_level
                data["materials_allowed"] = bool(cls.grade_level == 10 and cls.materials_enabled)
    elif user.role == "TEACHER":
        teacher = db.query(Teacher).filter(Teacher.user_id == user.id).first()
        if teacher:
            data["teacher_code"] = teacher.teacher_code
            data["materials_allowed"] = True
            assigned = []
            for a in teacher.assignments:
                cls = db.query(ClassRoom).filter(ClassRoom.id == a.class_id).first()
                if cls:
                    assigned.append({
                        "class_id": cls.id,
                        "class_code": cls.code,
                        "class_name": cls.name,
                        "grade_level": cls.grade_level,
                        "medium": a.medium,
                    })
            data["assigned_classes"] = assigned
    elif user.role == "ADMIN":
        data["materials_allowed"] = True
    return data

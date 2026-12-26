from __future__ import annotations

import os
import secrets
from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import PasswordResetToken, SiteSetting, Student, User, UserSession
from app.schemas import (
    AdminSetupRequest,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    ResetPasswordConfirmRequest,
)
from app.security import (
    check_login_rate_limit,
    clear_auth_cookies,
    create_user_session,
    get_client_ip,
    get_current_user_allow_password_change,
    hash_password,
    hash_token,
    log_security_event,
    set_auth_cookies,
    utcnow,
    validate_password_strength,
    verify_csrf,
    verify_password,
)
from app.services.auth_service import (
    authenticate_student_by_name_and_dob,
    authenticate_user_for_role,
    build_user_profile_dict,
    create_password_reset_token,
    format_dob_initial_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
settings = get_settings()


def _is_setup_completed(db: Session) -> bool:
    has_admin = db.query(User.id).filter(User.role == "ADMIN").first() is not None
    if has_admin:
        return True
    flag = db.query(SiteSetting).filter(SiteSetting.key == "admin_setup_completed").first()
    return bool(flag and flag.value.lower() == "true")


def _mark_setup_token_consumed(db: Session, raw_token: str, admin_user_id: int) -> None:
    token_hash = hash_token(raw_token)
    for key, val, desc in (
        ("admin_setup_completed", "true", "Locked after initial Admin account creation"),
        ("admin_setup_token_consumed_hash", token_hash, "SHA-256 hash of consumed one-time setup token"),
    ):
        row = db.query(SiteSetting).filter(SiteSetting.key == key).first()
        if row:
            row.value = val
            row.updated_by_id = admin_user_id
        else:
            db.add(SiteSetting(key=key, value=val, description=desc, updated_by_id=admin_user_id))


def _invalidate_runtime_setup_token() -> None:
    settings.ADMIN_SETUP_TOKEN = None
    os.environ.pop("ADMIN_SETUP_TOKEN", None)


@router.get("/setup-status")
def get_admin_setup_status(db: Session = Depends(get_db)):
    completed = _is_setup_completed(db)
    # Never expose token contents, prefix, or length
    return {
        "initialized": completed,
        "setup_token_configured": (not completed) and settings.has_valid_admin_setup_token,
    }


@router.post("/admin/setup", status_code=201)
def first_time_admin_setup(payload: AdminSetupRequest, request: Request, db: Session = Depends(get_db)):
    ip = get_client_ip(request)
    check_login_rate_limit(ip)

    if _is_setup_completed(db):
        log_security_event(
            db,
            "ADMIN_SETUP_BLOCKED",
            "Blocked attempt to access locked initial Admin setup endpoint.",
            severity="WARNING",
            ip_address=ip,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Initial Admin account is already created. The setup token has been permanently invalidated.",
        )

    configured_token = (settings.ADMIN_SETUP_TOKEN or "").strip()
    if not configured_token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Setup token is missing on the server. Configure ADMIN_SETUP_TOKEN in backend environment variables and restart the backend.",
        )
    if not settings.has_valid_admin_setup_token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ADMIN_SETUP_TOKEN must be a strong random secret (at least 24 characters, no placeholder text).",
        )

    provided_token = (payload.setup_token or "").strip()
    if not provided_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="One-time setup token is required.",
        )

    # Check if this token hash was already consumed
    consumed_row = db.query(SiteSetting).filter(SiteSetting.key == "admin_setup_token_consumed_hash").first()
    if consumed_row and secrets.compare_digest(consumed_row.value, hash_token(provided_token)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This setup token has already been used and invalidated.",
        )

    if not secrets.compare_digest(provided_token, configured_token):
        log_security_event(
            db,
            "ADMIN_SETUP_INVALID_TOKEN",
            "Failed initial Admin setup attempt with invalid setup token.",
            severity="WARNING",
            ip_address=ip,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid one-time setup token. Verify the value configured in your backend environment.",
        )

    username = payload.username.strip().lower()
    validate_password_strength(payload.password, forbidden_substrings=[username, provided_token])

    admin = User(
        username=username,
        password_hash=hash_password(payload.password),
        role="ADMIN",
        full_name=payload.full_name.strip(),
        email=payload.email.strip() if payload.email else None,
        is_active=True,
        must_change_password=False,
        password_changed_at=utcnow(),
    )
    try:
        db.add(admin)
        db.flush()
        # Permanently mark setup completed & record consumed token hash inside the same transaction
        _mark_setup_token_consumed(db, provided_token, admin.id)
        log_security_event(
            db,
            "ADMIN_INITIALIZED",
            f"Initial admin account '{username}' created and one-time setup token invalidated.",
            actor=admin,
            ip_address=ip,
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Admin setup could not complete (account already exists or username is taken).",
        )

    # Immediately invalidate the setup token in backend runtime memory
    _invalidate_runtime_setup_token()
    return {
        "message": "Initial Admin account created successfully. The setup token has been permanently invalidated. Please sign in on the Admin Login page."
    }


def _handle_login(role: str, payload: LoginRequest, request: Request, response: Response, db: Session):
    ip = get_client_ip(request)
    check_login_rate_limit(ip)
    user = authenticate_user_for_role(db, payload.username, payload.password, role, ip)
    jwt_token, csrf_token, _ = create_user_session(db, user, request)
    db.commit()
    set_auth_cookies(response, jwt_token, csrf_token, request=request)
    return {
        "user": build_user_profile_dict(db, user),
        "must_change_password": user.must_change_password,
        "csrf_token": csrf_token,
    }


@router.post("/admin/login")
def admin_login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    return _handle_login("ADMIN", payload, request, response, db)


@router.post("/teacher/login")
def teacher_login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    return _handle_login("TEACHER", payload, request, response, db)


@router.post("/student/login")
def student_login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = get_client_ip(request)
    check_login_rate_limit(ip)
    user = authenticate_student_by_name_and_dob(db, payload.username, payload.password, ip)
    jwt_token, csrf_token, _ = create_user_session(db, user, request)
    db.commit()
    set_auth_cookies(response, jwt_token, csrf_token, request=request)
    return {
        "user": build_user_profile_dict(db, user),
        "must_change_password": user.must_change_password,
        "csrf_token": csrf_token,
    }


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(settings.ACCESS_COOKIE_NAME)
    if token:
        try:
            from jose import jwt
            payload = jwt.decode(token, settings.effective_secret_key, algorithms=[settings.JWT_ALGORITHM])
            sid = payload.get("sid")
            if sid:
                db.query(UserSession).filter(UserSession.session_token_hash == hash_token(sid)).update(
                    {"is_revoked": True}
                )
                db.commit()
        except Exception:
            pass
    clear_auth_cookies(response, request=request)
    return {"message": "Signed out successfully."}


@router.get("/me")
def get_me(
    request: Request,
    user: User = Depends(get_current_user_allow_password_change),
    db: Session = Depends(get_db),
):
    csrf_cookie = request.cookies.get(settings.CSRF_COOKIE_NAME)
    return {
        "user": build_user_profile_dict(db, user),
        "csrf_token": csrf_cookie,
    }


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    user: User = Depends(get_current_user_allow_password_change),
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=400, detail="New password must be different from your current password.")

    forbidden = [user.username]
    if user.role == "STUDENT":
        st = db.query(Student).filter(Student.user_id == user.id).first()
        if st:
            forbidden.append(format_dob_initial_password(st.date_of_birth))
            forbidden.append(st.date_of_birth.strftime("%Y%m%d"))
            forbidden.append(st.student_id)

    validate_password_strength(payload.new_password, forbidden_substrings=forbidden)

    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    user.password_changed_at = utcnow()
    log_security_event(
        db,
        "PASSWORD_CHANGED",
        f"User '{user.username}' ({user.role}) changed their password.",
        actor=user,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Password updated successfully.", "user": build_user_profile_dict(db, user)}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)):
    ip = get_client_ip(request)
    check_login_rate_limit(ip)
    username = payload.username.strip().lower()
    user = db.query(User).filter(User.username == username, User.role == payload.role).first()
    # Generic response prevents user enumeration
    if user and user.is_active:
        create_password_reset_token(db, user)
        log_security_event(
            db,
            "PASSWORD_RESET_REQUESTED",
            f"Password reset requested for {payload.role} account '{username}'.",
            actor=user,
            ip_address=ip,
        )
        db.commit()
    return {
        "message": (
            "If an eligible account matches that username, a password reset request has been logged. "
            "For student and teacher accounts, please contact the JNANASIRI Administrator for secure password reset assistance."
        )
    }


@router.post("/reset-password")
def confirm_password_reset(payload: ResetPasswordConfirmRequest, request: Request, db: Session = Depends(get_db)):
    token_row = (
        db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.token_hash == hash_token(payload.token),
            PasswordResetToken.status == "ACTIVE",
        )
        .first()
    )
    if not token_row:
        raise HTTPException(status_code=400, detail="Invalid or expired password reset token.")
    exp = token_row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < utcnow():
        token_row.status = "EXPIRED"
        db.commit()
        raise HTTPException(status_code=400, detail="Password reset token has expired.")

    user = db.query(User).filter(User.id == token_row.user_id).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=400, detail="Account is not active.")

    validate_password_strength(payload.new_password, forbidden_substrings=[user.username])
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    user.password_changed_at = utcnow()
    user.failed_login_attempts = 0
    user.locked_until = None
    token_row.status = "USED"
    token_row.used_at = utcnow()

    # Revoke all existing sessions for security
    db.query(UserSession).filter(UserSession.user_id == user.id).update({"is_revoked": True})
    log_security_event(
        db,
        "PASSWORD_RESET_COMPLETED",
        f"Password reset completed for '{user.username}'. All active sessions revoked.",
        actor=user,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Password reset successfully. Please sign in with your new password."}

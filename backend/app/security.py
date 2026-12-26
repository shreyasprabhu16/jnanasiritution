from __future__ import annotations

import hashlib
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Callable
from urllib.parse import urlsplit

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError
from fastapi import Depends, HTTPException, Request, Response, status
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import RolePermission, SecurityAuditLog, Student, Teacher, User, UserSession

settings = get_settings()

# Argon2id (strong modern password hashing)
_ph = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)

# Simple in-memory sliding-window login rate limiter (per IP)
_login_attempts_by_ip: dict[str, deque[float]] = defaultdict(deque)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(plain_password: str) -> str:
    return _ph.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return _ph.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_secure_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "unknown")[:64]


def check_login_rate_limit(ip_address: str) -> None:
    now = time.monotonic()
    window = 60.0
    bucket = _login_attempts_by_ip[ip_address]
    while bucket and now - bucket[0] > window:
        bucket.popleft()
    if len(bucket) >= settings.LOGIN_RATE_LIMIT_PER_MINUTE:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Please wait a minute and try again.",
        )
    bucket.append(now)


def reset_rate_limit_for_tests() -> None:
    _login_attempts_by_ip.clear()


def log_security_event(
    db: Session,
    event_type: str,
    summary: str,
    *,
    severity: str = "INFO",
    actor: User | None = None,
    actor_username: str | None = None,
    actor_role: str | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    ip_address: str | None = None,
) -> None:
    entry = SecurityAuditLog(
        event_type=event_type,
        severity=severity,
        actor_user_id=actor.id if actor else None,
        actor_username=actor.username if actor else actor_username,
        actor_role=actor.role if actor else actor_role,
        target_type=target_type,
        target_id=str(target_id) if target_id is not None else None,
        ip_address=ip_address,
        summary=summary,
    )
    db.add(entry)
    db.flush()


def create_user_session(db: Session, user: User, request: Request) -> tuple[str, str, str]:
    """Creates a server-side session + signed JWT + CSRF token."""
    raw_session_id = generate_secure_token(32)
    session_hash = hash_token(raw_session_id)
    expires_at = utcnow() + timedelta(hours=settings.SESSION_EXPIRE_HOURS)

    session = UserSession(
        session_token_hash=session_hash,
        user_id=user.id,
        ip_address=get_client_ip(request),
        user_agent=(request.headers.get("user-agent") or "")[:255],
        expires_at=expires_at,
    )
    db.add(session)
    db.flush()

    payload = {
        "sub": user.public_id,
        "role": user.role,
        "sid": raw_session_id,
        "exp": expires_at,
        "iat": utcnow(),
    }
    jwt_token = jwt.encode(payload, settings.effective_secret_key, algorithm=settings.JWT_ALGORITHM)
    csrf_token = generate_secure_token(24)
    return jwt_token, csrf_token, raw_session_id


def _resolve_cookie_policy(request: Request | None) -> tuple[bool, str]:
    forwarded_proto = (request.headers.get("x-forwarded-proto", "") if request else "").lower()
    is_https = bool(request and (forwarded_proto == "https" or request.url.scheme == "https"))
    cookie_secure = settings.COOKIE_SECURE or settings.is_vercel or is_https

    configured_samesite = (settings.COOKIE_SAMESITE or "lax").strip().lower()
    if configured_samesite == "none" and cookie_secure:
        return True, "none"

    if cookie_secure and request is not None:
        origin = (request.headers.get("origin") or "").strip()
        host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").split(":")[0].lower()
        origin_host = (urlsplit(origin).hostname or "").lower() if origin else ""
        if origin_host and host and origin_host != host:
            # Separate Vercel frontend/backend origins require SameSite=None; Secure for credentials
            return True, "none"

    return cookie_secure, configured_samesite


def set_auth_cookies(
    response: Response,
    jwt_token: str,
    csrf_token: str,
    request: Request | None = None,
) -> None:
    max_age = settings.SESSION_EXPIRE_HOURS * 3600
    cookie_secure, cookie_samesite = _resolve_cookie_policy(request)
    response.set_cookie(
        key=settings.ACCESS_COOKIE_NAME,
        value=jwt_token,
        httponly=True,
        secure=cookie_secure,
        samesite=cookie_samesite,
        max_age=max_age,
        path="/",
        domain=settings.COOKIE_DOMAIN or None,
    )
    # Readable CSRF token cookie for double-submit header validation
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=cookie_secure,
        samesite=cookie_samesite,
        max_age=max_age,
        path="/",
        domain=settings.COOKIE_DOMAIN or None,
    )


def clear_auth_cookies(response: Response, request: Request | None = None) -> None:
    cookie_secure, cookie_samesite = _resolve_cookie_policy(request)
    response.delete_cookie(
        key=settings.ACCESS_COOKIE_NAME,
        path="/",
        domain=settings.COOKIE_DOMAIN or None,
        secure=cookie_secure,
        samesite=cookie_samesite,
    )
    response.delete_cookie(
        key=settings.CSRF_COOKIE_NAME,
        path="/",
        domain=settings.COOKIE_DOMAIN or None,
        secure=cookie_secure,
        samesite=cookie_samesite,
    )


def verify_csrf(request: Request) -> None:
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    cookie_csrf = request.cookies.get(settings.CSRF_COOKIE_NAME)
    header_csrf = request.headers.get("x-csrf-token")
    if cookie_csrf and header_csrf and secrets.compare_digest(cookie_csrf, header_csrf):
        return
    # Only enforce when an authenticated session cookie is present
    if request.cookies.get(settings.ACCESS_COOKIE_NAME):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token.",
        )


def _extract_authenticated_user(
    request: Request,
    db: Session,
    allow_must_change: bool = False,
) -> User:
    token = request.cookies.get(settings.ACCESS_COOKIE_NAME)
    if not token:
        auth_header = request.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")

    try:
        payload = jwt.decode(token, settings.effective_secret_key, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session.")

    public_id = payload.get("sub")
    raw_sid = payload.get("sid")
    token_role = payload.get("role")
    if not public_id or not raw_sid or not token_role:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed session token.")

    session_row = (
        db.query(UserSession)
        .filter(UserSession.session_token_hash == hash_token(raw_sid), UserSession.is_revoked.is_(False))
        .first()
    )
    if not session_row:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session has been revoked.")

    exp = session_row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < utcnow():
        session_row.is_revoked = True
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session has expired.")

    user = db.query(User).filter(User.public_id == public_id).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account is disabled or unavailable.")

    if user.role != token_role:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session role mismatch.")

    # Extra check: if teacher/student domain record is disabled, revoke immediately
    if user.role == "TEACHER":
        teacher = db.query(Teacher).filter(Teacher.user_id == user.id).first()
        if not teacher or teacher.status != "ACTIVE":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Teacher account is disabled.")
    elif user.role == "STUDENT":
        student = db.query(Student).filter(Student.user_id == user.id).first()
        if not student or student.status != "APPROVED":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Student account is not active.")

    if not allow_must_change and user.must_change_password:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="PASSWORD_CHANGE_REQUIRED: You must change your initial password before accessing the dashboard.",
        )

    # Update last_seen lazily (avoid excessive writes)
    last_seen = session_row.last_seen_at
    if last_seen.tzinfo is None:
        last_seen = last_seen.replace(tzinfo=timezone.utc)
    if (utcnow() - last_seen).total_seconds() > 120:
        session_row.last_seen_at = utcnow()
        db.commit()

    return user


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    return _extract_authenticated_user(request, db, allow_must_change=False)


def get_current_user_allow_password_change(request: Request, db: Session = Depends(get_db)) -> User:
    return _extract_authenticated_user(request, db, allow_must_change=True)


def require_roles(*allowed_roles: str) -> Callable:
    def _dep(request: Request, user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource.",
            )
        return user
    return _dep


def check_role_permission(db: Session, role: str, permission_key: str) -> bool:
    if role == "ADMIN":
        return True
    perm = (
        db.query(RolePermission)
        .filter(RolePermission.role == role, RolePermission.permission_key == permission_key)
        .first()
    )
    if perm is None:
        return True
    return bool(perm.is_allowed)


def validate_password_strength(password: str, forbidden_substrings: list[str] | None = None) -> None:
    if len(password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters long.")
    has_upper = any(c.isupper() for c in password)
    has_lower = any(c.islower() for c in password)
    has_digit = any(c.isdigit() for c in password)
    if not (has_upper and has_lower and has_digit):
        raise HTTPException(
            status_code=400,
            detail="Password must contain uppercase letters, lowercase letters, and numbers.",
        )
    if forbidden_substrings:
        lower_pw = password.lower()
        for sub in forbidden_substrings:
            if sub and len(sub) >= 4 and sub.lower() in lower_pw:
                raise HTTPException(
                    status_code=400,
                    detail="New password must not reuse your initial DOB password or username.",
                )

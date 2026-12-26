from __future__ import annotations

import threading
from contextlib import asynccontextmanager
from datetime import date

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import (
    Base,
    DATABASE_CONFIG_ERROR,
    SessionLocal,
    engine,
    get_database_config_status,
    is_postgres_configured,
)
from app.models import (
    AcademicYear,
    ClassRoom,
    RolePermission,
    SiteSetting,
    Student,
    Subject,
    User,
)
from app.routers import admin, auth, materials, public, reports, student, teacher
from app.security import hash_password, log_security_event, utcnow
from app.services.auth_service import ensure_student_login_account

settings = get_settings()

STANDARD_SUBJECTS = [
    ("Kannada", "KAN"),
    ("English", "ENG"),
    ("Hindi", "HIN"),
    ("Mathematics", "MAT"),
    ("Science", "SCI"),
    ("Social Science", "SOC"),
]


def seed_reference_data(db: Session) -> None:
    # 1. Classes: 8th, 9th, 10th (materials_enabled ONLY for 10th!)
    class_defs = [
        ("8TH", "8th Standard", 8, False),
        ("9TH", "9th Standard", 9, False),
        ("10TH", "10th Standard", 10, True),
    ]
    class_map: dict[int, ClassRoom] = {}
    for code, name, grade, mat_enabled in class_defs:
        cls = db.query(ClassRoom).filter(ClassRoom.grade_level == grade).first()
        if not cls:
            cls = ClassRoom(code=code, name=name, grade_level=grade, materials_enabled=mat_enabled, is_active=True)
            db.add(cls)
            db.flush()
        else:
            cls.materials_enabled = mat_enabled
        class_map[grade] = cls

    # 2. Subjects for 10th (both Kannada & English medium) + 8th/9th baseline
    for grade, cls in class_map.items():
        for med in ("Kannada", "English"):
            for subj_name, subj_code in STANDARD_SUBJECTS:
                exists = (
                    db.query(Subject.id)
                    .filter(Subject.class_id == cls.id, Subject.medium == med, Subject.name == subj_name)
                    .first()
                )
                if not exists:
                    db.add(Subject(class_id=cls.id, medium=med, name=subj_name, code=subj_code, is_active=True))

    # 3. Current Academic Year
    if db.query(AcademicYear).count() == 0:
        today = date.today()
        start_yr = today.year if today.month >= 5 else today.year - 1
        db.add(
            AcademicYear(
                name=f"{start_yr}-{str(start_yr + 1)[-2:]}",
                start_date=date(start_yr, 6, 1),
                end_date=date(start_yr + 1, 4, 30),
                is_current=True,
                is_active=True,
            )
        )

    # 4. Default site settings
    default_settings = {
        "brand_name": ("JNANASIRI", "Website brand name"),
        "tagline": ("Quality Education – Bright Future", "Homepage tagline"),
        "teaching_experience": ("10+ Years of Experience", "Teaching experience highlight"),
        "min_attendance_percentage": ("75", "Minimum required attendance percentage"),
        "contact_phone": ("", "Public contact phone number"),
        "contact_email": ("", "Public contact email address"),
        "address": ("", "Tuition centre address"),
        "student_registration_open": ("true", "Allow public student registrations"),
    }
    for k, (val, desc) in default_settings.items():
        if not db.query(SiteSetting.id).filter(SiteSetting.key == k).first():
            db.add(SiteSetting(key=k, value=val, description=desc))

    # 5. Configurable Role Permissions
    default_perms = [
        ("TEACHER", "take_attendance", True, "Allow teachers to mark daily attendance"),
        ("TEACHER", "edit_attendance", True, "Allow teachers to edit previously marked attendance with audit trail"),
        ("TEACHER", "upload_materials", True, "Allow teachers to upload 10th Standard study materials"),
        ("TEACHER", "publish_announcements", True, "Allow teachers to publish announcements"),
        ("STUDENT", "view_materials_10th", True, "Allow approved 10th Standard students to view authorized study materials"),
    ]
    for role, key, allowed, desc in default_perms:
        if not db.query(RolePermission.id).filter(RolePermission.role == role, RolePermission.permission_key == key).first():
            db.add(RolePermission(role=role, permission_key=key, is_allowed=allowed, description=desc))

    # 6. Secure first-time Admin bootstrap from environment variables ONLY (never hardcoded!)
    if (
        settings.INITIAL_ADMIN_USERNAME
        and settings.INITIAL_ADMIN_PASSWORD
        and not db.query(User.id).filter(User.role == "ADMIN").first()
    ):
        admin_username = settings.INITIAL_ADMIN_USERNAME.strip().lower()
        admin = User(
            username=admin_username,
            password_hash=hash_password(settings.INITIAL_ADMIN_PASSWORD),
            role="ADMIN",
            full_name=settings.INITIAL_ADMIN_FULL_NAME,
            email=settings.INITIAL_ADMIN_EMAIL,
            is_active=True,
            must_change_password=False,
            password_changed_at=utcnow(),
        )
        db.add(admin)
        db.flush()
        log_security_event(
            db,
            "ADMIN_BOOTSTRAPPED",
            f"Initial admin account '{admin_username}' created from environment configuration.",
            actor=admin,
        )

    # 7. Ensure all existing non-rejected/non-disabled student records have a linked login account
    unlinked_students = (
        db.query(Student)
        .filter(Student.user_id.is_(None), Student.status.in_(["PENDING", "APPROVED"]))
        .all()
    )
    for st in unlinked_students:
        ensure_student_login_account(db, st, action_label="AUTO_LINKED", commit=False)

    db.commit()


def _ensure_new_columns() -> None:
    """Safely adds newly introduced columns to existing DB tables without dropping student or user data."""
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())
    table_alters: dict[str, dict[str, str]] = {
        "study_materials": {
            "original_filename": "ALTER TABLE study_materials ADD COLUMN original_filename VARCHAR(255)",
            "academic_year_id": "ALTER TABLE study_materials ADD COLUMN academic_year_id INTEGER",
            "file_sha256": "ALTER TABLE study_materials ADD COLUMN file_sha256 VARCHAR(64)",
            "folder_path": "ALTER TABLE study_materials ADD COLUMN folder_path VARCHAR(255)",
            "status": "ALTER TABLE study_materials ADD COLUMN status VARCHAR(24) NOT NULL DEFAULT 'ACTIVE'",
        },
        "users": {
            "must_change_password": "ALTER TABLE users ADD COLUMN must_change_password BOOLEAN NOT NULL DEFAULT FALSE",
            "failed_login_attempts": "ALTER TABLE users ADD COLUMN failed_login_attempts INTEGER NOT NULL DEFAULT 0",
            "locked_until": "ALTER TABLE users ADD COLUMN locked_until TIMESTAMP",
            "last_login_at": "ALTER TABLE users ADD COLUMN last_login_at TIMESTAMP",
            "password_changed_at": "ALTER TABLE users ADD COLUMN password_changed_at TIMESTAMP",
        },
        "students": {
            "consent_timestamp": "ALTER TABLE students ADD COLUMN consent_timestamp TIMESTAMP",
            "rejection_reason": "ALTER TABLE students ADD COLUMN rejection_reason TEXT",
            "approved_by_id": "ALTER TABLE students ADD COLUMN approved_by_id INTEGER",
            "approved_at": "ALTER TABLE students ADD COLUMN approved_at TIMESTAMP",
        },
    }
    with engine.begin() as conn:
        for table_name, ddl_map in table_alters.items():
            if table_name not in table_names:
                continue
            existing = {c["name"] for c in inspector.get_columns(table_name)}
            for col, ddl in ddl_map.items():
                if col not in existing:
                    conn.execute(text(ddl))


_init_lock = threading.Lock()
_init_done = False


def _initialize_database() -> None:
    global _init_done
    if _init_done:
        return
    with _init_lock:
        if _init_done:
            return
        Base.metadata.create_all(bind=engine)
        _ensure_new_columns()
        db = SessionLocal()
        try:
            seed_reference_data(db)
        except IntegrityError:
            # Concurrent serverless cold-start instances raced to seed reference rows.
            db.rollback()
        finally:
            db.close()
        _init_done = True


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        _initialize_database()
    except Exception:
        # Never crash ASGI boot on transient DB unavailability; middleware handles cleanly
        pass
    yield


app = FastAPI(
    title="JNANASIRI Tuition Management System API",
    description="Secure Role-Based API for JNANASIRI (8th, 9th, 10th Standard | Kannada & English Medium)",
    version="1.0.0",
    docs_url="/api/docs" if not settings.is_production else None,
    redoc_url=None,
    lifespan=lifespan,
)

# Security Headers + Serverless DB Init Guard Middleware
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    path = request.url.path
    if request.method != "OPTIONS" and path.startswith("/api/") and path != "/api/health":
        if settings.is_vercel and not is_postgres_configured:
            return JSONResponse(
                status_code=503,
                content={
                    "detail": DATABASE_CONFIG_ERROR
                    or "PostgreSQL DATABASE_URL is not configured in Vercel Project Settings. Add DATABASE_URL (and JWT_SECRET_KEY) and redeploy."
                },
            )
        if not _init_done:
            try:
                _initialize_database()
            except (SQLAlchemyError, OSError, ValueError):
                return JSONResponse(
                    status_code=503,
                    content={"detail": "Database connection failed. Verify DATABASE_URL and network/SSL settings in Vercel."},
                )
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if settings.is_production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


# CORS (strict origins with credentials)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_origin_regex=settings.CORS_ORIGIN_REGEX or None,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token", "Authorization"],
    expose_headers=["Content-Disposition"],
)


@app.exception_handler(Exception)
async def safe_exception_handler(request: Request, exc: Exception):
    # Never leak stack traces or secrets in production
    if isinstance(exc, RuntimeError) and "JWT_SECRET_KEY" in str(exc):
        return JSONResponse(status_code=503, content={"detail": str(exc)})
    if isinstance(exc, OperationalError):
        return JSONResponse(
            status_code=503,
            content={"detail": "Database connection failed. Verify DATABASE_URL and ensure PostgreSQL is running."},
        )
    if settings.DEBUG:
        return JSONResponse(status_code=500, content={"detail": str(exc)})
    return JSONResponse(status_code=500, content={"detail": "An internal server error occurred."})


@app.get("/api/health", tags=["Health"])
def health_check():
    db_cfg = get_database_config_status()
    db_status = "unconfigured" if (settings.is_vercel and not is_postgres_configured) else "ok"
    db_error = None
    if db_status == "ok":
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception as exc:
            db_status = "unavailable"
            db_error = type(exc).__name__
    jwt_secret = (settings.JWT_SECRET_KEY or "").strip()
    jwt_configured = bool(
        jwt_secret
        and len(jwt_secret) >= 24
        and "CHANGE_ME" not in jwt_secret
    )
    missing_env_vars = []
    if settings.is_vercel and not is_postgres_configured:
        missing_env_vars.append("DATABASE_URL")
    if settings.is_production and not jwt_configured:
        missing_env_vars.append("JWT_SECRET_KEY")

    overall_ok = db_status == "ok" and (jwt_configured or not settings.is_production)
    res = {
        "status": "ok" if overall_ok else "degraded",
        "service": "JNANASIRI API",
        "database": db_status,
        "database_source": db_cfg["source"],
        "jwt_configured": jwt_configured,
        "runtime": "vercel-serverless" if settings.is_vercel else "standard",
    }
    if missing_env_vars:
        res["missing_env_vars"] = missing_env_vars
    if DATABASE_CONFIG_ERROR:
        res["config_error"] = DATABASE_CONFIG_ERROR
    if db_error:
        res["database_error"] = db_error
    return res


app.include_router(public.router)
app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(teacher.router)
app.include_router(student.router)
app.include_router(materials.router)
app.include_router(reports.router)

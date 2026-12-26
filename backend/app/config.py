from __future__ import annotations

import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    APP_NAME: str = "JNANASIRI"

    # Database: PostgreSQL in production (postgresql+psycopg://...)
    DATABASE_URL: str = f"sqlite:///{(BACKEND_ROOT / 'jnanasiri_local.db').as_posix()}"

    # JWT & Session
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    SESSION_EXPIRE_HOURS: int = 12

    # Cookies
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"
    COOKIE_DOMAIN: str | None = None
    ACCESS_COOKIE_NAME: str = "jnanasiri_session"
    CSRF_COOKIE_NAME: str = "jnanasiri_csrf"

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,https://jnanasiritution.vercel.app,https://jnanasiritution-yj6b.vercel.app"
    CORS_ORIGIN_REGEX: str = r"https://.*\.vercel\.app"

    # First-time admin bootstrap (env vars ONLY — never hardcoded!)
    INITIAL_ADMIN_USERNAME: str | None = None
    INITIAL_ADMIN_PASSWORD: str | None = None
    INITIAL_ADMIN_EMAIL: str | None = None
    INITIAL_ADMIN_FULL_NAME: str = "System Administrator"
    ADMIN_SETUP_TOKEN: str | None = None

    # Rate limit & lockout
    MAX_FAILED_LOGIN_ATTEMPTS: int = 5
    LOCKOUT_MINUTES: int = 15
    LOGIN_RATE_LIMIT_PER_MINUTE: int = 20

    # Protected file storage & bulk upload limits
    PRIVATE_STORAGE_DIR: str = str(BACKEND_ROOT / "private_storage")
    MAX_MATERIAL_FILE_SIZE_MB: int = 25
    MAX_BULK_UPLOAD_FILES: int = 20

    # Google Drive API (backend-only secrets; NEVER returned in API responses)
    GOOGLE_DRIVE_FOLDER_ID: str | None = None
    GOOGLE_SERVICE_ACCOUNT_FILE: str | None = None
    GOOGLE_SERVICE_ACCOUNT_JSON_B64: str | None = None
    GOOGLE_OAUTH_CLIENT_ID: str | None = None
    GOOGLE_OAUTH_CLIENT_SECRET: str | None = None
    GOOGLE_OAUTH_REFRESH_TOKEN: str | None = None
    GOOGLE_DRIVE_KANNADA_FOLDER_ID: str | None = None
    GOOGLE_DRIVE_ENGLISH_FOLDER_ID: str | None = None

    # Attendance policy
    MIN_ATTENDANCE_PERCENTAGE: float = 75.0

    @property
    def cors_origins_list(self) -> List[str]:
        origins = [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]
        for env_key in ("VERCEL_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
            host = (os.getenv(env_key) or "").strip().rstrip("/")
            if host:
                origin = host if host.startswith("http") else f"https://{host}"
                if origin not in origins:
                    origins.append(origin)
        return origins

    @property
    def is_vercel(self) -> bool:
        return bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV") or os.getenv("VERCEL_URL"))

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production" or self.is_vercel

    @property
    def effective_secret_key(self) -> str:
        secret = (self.JWT_SECRET_KEY or "").strip()
        if secret and len(secret) >= 24 and "CHANGE_ME" not in secret:
            return secret
        if self.is_production and not self.is_vercel:
            raise RuntimeError("JWT_SECRET_KEY must be set to a strong random value in production.")
        if self.is_vercel:
            raise RuntimeError("JWT_SECRET_KEY environment variable is missing in Vercel Project Settings.")
        # Ephemeral dev secret per process — forces setting env var for persistent prod sessions
        global _DEV_EPHEMERAL_SECRET
        if _DEV_EPHEMERAL_SECRET is None:
            _DEV_EPHEMERAL_SECRET = secrets.token_urlsafe(48)
        return _DEV_EPHEMERAL_SECRET

    @property
    def storage_path(self) -> Path:
        if self.is_vercel and (
            not self.PRIVATE_STORAGE_DIR or self.PRIVATE_STORAGE_DIR == str(BACKEND_ROOT / "private_storage")
        ):
            p = Path("/tmp/jnanasiri_private_storage")
        else:
            p = Path(self.PRIVATE_STORAGE_DIR)
            if not p.is_absolute():
                p = BACKEND_ROOT / p
        try:
            p.mkdir(parents=True, exist_ok=True)
        except OSError:
            p = Path("/tmp/jnanasiri_private_storage")
            p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def has_valid_admin_setup_token(self) -> bool:
        tok = (self.ADMIN_SETUP_TOKEN or "").strip()
        if len(tok) < 24:
            return False
        upper = tok.upper()
        for placeholder in ("CHANGE_ME", "YOUR_", "EXAMPLE", "PLACEHOLDER", "SECRET_TOKEN"):
            if placeholder in upper:
                return False
        return True

    @property
    def drive_is_configured(self) -> bool:
        has_folder = bool(self.GOOGLE_DRIVE_FOLDER_ID)
        has_sa = bool(self.GOOGLE_SERVICE_ACCOUNT_FILE or self.GOOGLE_SERVICE_ACCOUNT_JSON_B64)
        has_oauth = bool(
            self.GOOGLE_OAUTH_CLIENT_ID
            and self.GOOGLE_OAUTH_CLIENT_SECRET
            and self.GOOGLE_OAUTH_REFRESH_TOKEN
        )
        return has_folder and (has_sa or has_oauth)


_DEV_EPHEMERAL_SECRET: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()


# Ensure storage directory exists safely (never crashes on read-only serverless FS)
try:
    os.makedirs(get_settings().storage_path, exist_ok=True)
except OSError:
    pass

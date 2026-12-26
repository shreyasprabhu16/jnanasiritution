from __future__ import annotations

import os
from urllib.parse import parse_qsl, quote_plus, urlencode, urlsplit, urlunsplit

from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import NullPool

from app.config import get_settings

settings = get_settings()

_UNSUPPORTED_PSYCOPG_PARAMS = {"pgbouncer", "connection_limit", "pool_timeout", "schema"}


def _normalize_database_url(raw_url: str) -> str:
    """Normalizes managed-host Postgres URLs to SQLAlchemy 2.0 + psycopg v3 driver."""
    url = raw_url.strip()
    if url.startswith("DATABASE_URL="):
        url = url[len("DATABASE_URL="):].strip()
    if url.lower().startswith("psql "):
        url = url[5:].strip()
    url = url.strip('"').strip("'").strip()
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    elif url.startswith("postgresql+psycopg2://"):
        url = "postgresql+psycopg://" + url[len("postgresql+psycopg2://"):]

    if url.startswith("postgresql+psycopg://"):
        parts = urlsplit(url)
        if parts.query:
            filtered = []
            has_sslmode = False
            needs_ssl_require = False
            for k, v in parse_qsl(parts.query, keep_blank_values=True):
                kl = k.lower()
                if kl in _UNSUPPORTED_PSYCOPG_PARAMS:
                    continue
                if kl == "ssl":
                    if v.lower() in ("true", "1", "require"):
                        needs_ssl_require = True
                    continue
                if kl == "sslmode":
                    has_sslmode = True
                filtered.append((k, v))
            if needs_ssl_require and not has_sslmode:
                filtered.append(("sslmode", "require"))
            url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(filtered), parts.fragment))
    return url


_POSTGRES_ENV_CANDIDATES = (
    "DATABASE_URL",
    "POSTGRES_URL",
    "POSTGRES_URL_NON_POOLING",
    "DATABASE_URL_UNPOOLED",
    "POSTGRES_PRISMA_URL",
    "NEON_DATABASE_URL",
    "SUPABASE_DB_URL",
)


def _build_url_from_pg_env() -> tuple[str, str]:
    """Supports discrete PG* / POSTGRES_* env vars injected by managed Postgres integrations."""
    host = (os.getenv("PGHOST") or os.getenv("POSTGRES_HOST") or "").strip()
    user = (os.getenv("PGUSER") or os.getenv("POSTGRES_USER") or "").strip()
    password = os.getenv("PGPASSWORD") or os.getenv("POSTGRES_PASSWORD") or ""
    dbname = (os.getenv("PGDATABASE") or os.getenv("POSTGRES_DATABASE") or "postgres").strip()
    port = (os.getenv("PGPORT") or os.getenv("POSTGRES_PORT") or "5432").strip()
    sslmode = (os.getenv("PGSSLMODE") or "require").strip()
    if host and user:
        auth = f"{quote_plus(user)}:{quote_plus(password)}" if password else quote_plus(user)
        return f"postgresql+psycopg://{auth}@{host}:{port}/{dbname}?sslmode={quote_plus(sslmode)}", "PGHOST"
    return "", ""


def _resolve_runtime_database_config() -> tuple[str, str, str | None]:
    raw = ""
    source = ""
    for key in _POSTGRES_ENV_CANDIDATES:
        val = (os.getenv(key) or "").strip()
        if val:
            raw = val
            source = key
            break
    if not raw:
        raw, source = _build_url_from_pg_env()
    if not raw:
        raw = settings.DATABASE_URL
        source = "settings.DATABASE_URL"
    normalized = _normalize_database_url(raw)

    if settings.is_vercel:
        if normalized.startswith("sqlite:///") and "/tmp/" not in normalized:
            return (
                "sqlite:////tmp/jnanasiri_ephemeral_unconfigured.db",
                "unconfigured",
                "PostgreSQL DATABASE_URL is not configured in Vercel Project Settings. Add DATABASE_URL (and JWT_SECRET_KEY) and redeploy.",
            )
        if not normalized.startswith("postgresql+psycopg://"):
            return (
                "sqlite:////tmp/jnanasiri_ephemeral_unconfigured.db",
                source or "invalid",
                f"{source or 'DATABASE_URL'} must be a valid PostgreSQL connection URI starting with postgresql:// or postgres://.",
            )
        if "CHANGE_ME" in normalized or "YOUR_" in normalized.upper():
            return (
                "sqlite:////tmp/jnanasiri_ephemeral_unconfigured.db",
                source or "placeholder",
                f"{source or 'DATABASE_URL'} still contains placeholder text. Replace it with your real hosted PostgreSQL URI and redeploy.",
            )
        parsed = urlsplit(normalized)
        host = (parsed.hostname or "").lower()
        if not host or host in ("localhost", "127.0.0.1", "::1", "postgres"):
            return (
                "sqlite:////tmp/jnanasiri_ephemeral_unconfigured.db",
                source,
                f"{source} points to '{host or 'empty host'}', which is unreachable from Vercel serverless. Set DATABASE_URL to your hosted PostgreSQL connection URI (e.g., Neon or Supabase) and redeploy.",
            )
    return normalized, source, None


DATABASE_URL, DATABASE_SOURCE, DATABASE_CONFIG_ERROR = _resolve_runtime_database_config()
is_sqlite = DATABASE_URL.startswith("sqlite")
is_postgres_configured = (not is_sqlite) and (DATABASE_CONFIG_ERROR is None)


def get_database_config_status() -> dict:
    return {
        "configured": is_postgres_configured if settings.is_vercel else True,
        "source": DATABASE_SOURCE if (is_postgres_configured or not settings.is_vercel) else "unconfigured",
        "error": DATABASE_CONFIG_ERROR,
    }

engine_kwargs: dict = {
    "future": True,
    "pool_pre_ping": True,
}
if is_sqlite:
    engine_kwargs["connect_args"] = {"check_same_thread": False}
elif settings.is_vercel:
    # Serverless functions should not hold persistent pools or server-side prepared statements
    # (prevents PgBouncer / Neon transaction pooler errors and 504 timeouts).
    engine_kwargs["poolclass"] = NullPool
    engine_kwargs["connect_args"] = {"prepare_threshold": None, "connect_timeout": 10}
else:
    engine_kwargs["pool_size"] = 10
    engine_kwargs["max_overflow"] = 20

engine = create_engine(DATABASE_URL, **engine_kwargs)

if is_sqlite:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

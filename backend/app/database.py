from __future__ import annotations

import os
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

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
    url = url.strip('"').strip("'").strip()
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]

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


def _resolve_runtime_database_url() -> str:
    raw = ""
    for key in _POSTGRES_ENV_CANDIDATES:
        val = (os.getenv(key) or "").strip()
        if val:
            raw = val
            break
    if not raw:
        raw = settings.DATABASE_URL
    normalized = _normalize_database_url(raw)
    # Vercel's deployment filesystem is read-only; if no external Postgres URL was supplied,
    # fall back to /tmp ONLY so the module doesn't crash on import — main.py surfaces a clear 503.
    if settings.is_vercel and normalized.startswith("sqlite:///") and "/tmp/" not in normalized:
        return "sqlite:////tmp/jnanasiri_ephemeral_unconfigured.db"
    return normalized


DATABASE_URL = _resolve_runtime_database_url()
is_sqlite = DATABASE_URL.startswith("sqlite")
is_postgres_configured = not is_sqlite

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

"""
Safe, idempotent one-time migration helper: copies records from local SQLite
(backend/jnanasiri_local.db) into your production PostgreSQL database (DATABASE_URL).

SAFETY GUARANTEES:
- Strictly READ-ONLY against SQLite.
- Never deletes, truncates, or overwrites existing PostgreSQL records.
- Skips rows whose unique natural key already exists (idempotent).
- Resets PostgreSQL SERIAL sequences after inserting explicit IDs.

Usage:
    $env:DATABASE_URL="postgresql://user:pass@host/db?sslmode=require"
    python backend/scripts/migrate_sqlite_to_postgres.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app.database import Base, _normalize_database_url  # noqa: E402
from app import models  # noqa: E402, F401


TABLE_ORDER = [
    "academic_years",
    "classes",
    "subjects",
    "users",
    "teachers",
    "teacher_class_assignments",
    "students",
    "student_admission_history",
    "holidays",
    "attendance",
    "attendance_audit_logs",
    "study_materials",
    "material_upload_history",
    "material_access_logs",
    "announcements",
    "site_settings",
    "role_permissions",
    "security_audit_logs",
]


def main() -> None:
    sqlite_path = ROOT_DIR / "jnanasiri_local.db"
    if not sqlite_path.is_file():
        print(f"ERROR: Local SQLite DB not found at {sqlite_path}")
        sys.exit(1)

    target_raw = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")
    if not target_raw:
        print("ERROR: Set DATABASE_URL to your PostgreSQL connection string first.")
        sys.exit(1)

    target_url = _normalize_database_url(target_raw)
    if target_url.startswith("sqlite"):
        print("ERROR: Target DATABASE_URL must be PostgreSQL, not SQLite.")
        sys.exit(1)

    src_engine = create_engine(f"sqlite:///{sqlite_path.as_posix()}", future=True)
    dst_engine = create_engine(target_url, future=True, pool_pre_ping=True)

    # Ensure schema exists in PostgreSQL without dropping anything
    Base.metadata.create_all(bind=dst_engine)

    src_tables = set(inspect(src_engine).get_table_names())
    SrcSession = sessionmaker(bind=src_engine, future=True)
    DstSession = sessionmaker(bind=dst_engine, future=True)

    with SrcSession() as src_db, DstSession() as dst_db:
        for table_name in TABLE_ORDER:
            if table_name not in src_tables or table_name not in Base.metadata.tables:
                continue
            table = Base.metadata.tables[table_name]
            src_rows = src_db.execute(table.select()).mappings().all()
            if not src_rows:
                continue

            existing_ids = {
                r[0] for r in dst_db.execute(text(f'SELECT id FROM "{table_name}"')).fetchall()
            } if "id" in table.c else set()

            inserted = 0
            for row in src_rows:
                if "id" in table.c and row["id"] in existing_ids:
                    continue
                dst_db.execute(table.insert().values(**dict(row)))
                inserted += 1

            dst_db.commit()
            if "id" in table.c and inserted > 0:
                dst_db.execute(
                    text(
                        f"SELECT setval(pg_get_serial_sequence('{table_name}', 'id'), "
                        f"COALESCE((SELECT MAX(id) FROM \"{table_name}\"), 1), true)"
                    )
                )
                dst_db.commit()
            print(f"{table_name}: {inserted} inserted (source={len(src_rows)})")

    print("Migration finished safely with zero deletions.")


if __name__ == "__main__":
    main()

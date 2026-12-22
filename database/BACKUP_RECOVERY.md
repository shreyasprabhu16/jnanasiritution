# PostgreSQL Backup & Recovery Procedures

## Daily Automated Backup (pg_dump)

```bash
#!/usr/bin/env bash
set -euo pipefail
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_FILE="/backups/jnanasiri_${TIMESTAMP}.dump"

pg_dump --format=custom --no-owner --no-privileges \
  --dbname="$DATABASE_URL" \
  --file="$BACKUP_FILE"

# Encrypt backup at rest
gpg --symmetric --cipher-algo AES256 "$BACKUP_FILE"
rm -f "$BACKUP_FILE"

# Retain last 30 days
find /backups -name "jnanasiri_*.dump.gpg" -mtime +30 -delete
```

## Restore Procedure (pg_restore)

```bash
gpg --decrypt jnanasiri_YYYYMMDD_HHMMSS.dump.gpg > restore.dump
pg_restore --clean --if-exists --no-owner --dbname="$DATABASE_URL" restore.dump
rm -f restore.dump
```

## Managed PostgreSQL (Render / Railway / Neon / Supabase)
- Enable automated daily point-in-time recovery (PITR) backups.
- Restrict database access using TLS (`?sslmode=require`) and private VPC / IP allowlisting.
- Store `private_storage/` PDFs in periodic encrypted object-storage backups or private Google Drive.

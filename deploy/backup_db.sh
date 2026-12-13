#!/usr/bin/env bash
# Automated PostgreSQL compressed backup with 14-day retention
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
CONTAINER_NAME="${POSTGRES_CONTAINER:-deploy-postgres-1}"
DB_USER="${POSTGRES_USER:-smartprinter}"
DB_NAME="${POSTGRES_DB:-smartprinter}"

mkdir -p "$BACKUP_DIR"
STAMP=$(date -u +"%Y%m%d_%H%M%S")
OUT_FILE="${BACKUP_DIR}/smartprinter_${STAMP}.sql.gz"

echo "Creating PostgreSQL backup: ${OUT_FILE}"
docker exec "$CONTAINER_NAME" pg_dump -U "$DB_USER" -d "$DB_NAME" | gzip > "$OUT_FILE"

find "$BACKUP_DIR" -name "smartprinter_*.sql.gz" -mtime +"$RETENTION_DAYS" -delete
echo "Backup complete. Retained last ${RETENTION_DAYS} days."

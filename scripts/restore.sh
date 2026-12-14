#!/usr/bin/env bash
# Restore an encrypted APAR Portal PostgreSQL backup.
# DESTRUCTIVE: drops and recreates the public schema before restoring.
#
# Usage:
#   docker compose exec -T web /app/scripts/restore.sh /backups/apar_....dump.gpg --confirm
#
# Requires POSTGRES_* env (same as backup.sh) plus a GPG key/passphrase.
set -euo pipefail

usage() {
  echo "Usage: $0 <backup.dump.gpg> --confirm" >&2
  exit 2
}

[ $# -ge 2 ] || usage
archive="$1"
confirm="$2"
[ "$confirm" = "--confirm" ] || usage
[ -f "$archive" ] || { echo "Backup not found: $archive" >&2; exit 1; }

: "${POSTGRES_DB:=apar}"
: "${POSTGRES_USER:=apar}"
: "${POSTGRES_HOST:=db}"
: "${POSTGRES_PORT:=5432}"
: "${BACKUP_GPG_PASSPHRASE_FILE:=}"

if [ -z "${POSTGRES_PASSWORD:-}" ]; then
  echo "ERROR: POSTGRES_PASSWORD is not set" >&2
  exit 1
fi
export PGPASSWORD="$POSTGRES_PASSWORD"

echo "This will REPLACE the contents of database '$POSTGRES_DB' on '$POSTGRES_HOST'."
echo "Archive: $archive"
sleep 3

if [ -f "${archive}.sha256" ]; then
  echo "[restore] verifying checksum"
  (cd "$(dirname "$archive")" && sha256sum -c "$(basename "$archive").sha256")
fi

decrypt() {
  if [ -n "${BACKUP_GPG_RECIPIENT:-}" ]; then
    gpg --batch --quiet --decrypt "$archive"
  else
    [ -n "$BACKUP_GPG_PASSPHRASE_FILE" ] || { echo "Set BACKUP_GPG_RECIPIENT or BACKUP_GPG_PASSPHRASE_FILE" >&2; exit 1; }
    gpg --batch --quiet --pinentry-mode loopback \
        --passphrase-file "$BACKUP_GPG_PASSPHRASE_FILE" \
        --decrypt "$archive"
  fi
}

echo "[restore] terminating existing connections"
psql --host="$POSTGRES_HOST" --port="$POSTGRES_PORT" --username="$POSTGRES_USER" \
     --dbname=postgres -v ON_ERROR_STOP=1 \
     -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$POSTGRES_DB' AND pid <> pg_backend_pid();"

echo "[restore] dropping and recreating schema"
psql --host="$POSTGRES_HOST" --port="$POSTGRES_PORT" --username="$POSTGRES_USER" \
     --dbname="$POSTGRES_DB" -v ON_ERROR_STOP=1 \
     -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"

echo "[restore] restoring archive"
decrypt | pg_restore \
  --host="$POSTGRES_HOST" \
  --port="$POSTGRES_PORT" \
  --username="$POSTGRES_USER" \
  --dbname="$POSTGRES_DB" \
  --no-owner \
  --no-privileges \
  --exit-on-error

echo "[restore] complete. Run 'python manage.py migrate --check' and smoke-test sign-in."

#!/usr/bin/env bash
# Encrypted nightly PostgreSQL backup for APAR Portal.
# Run from the web container or any host with pg_dump/gpg installed:
#   docker compose exec -T web /app/scripts/backup.sh
#
# Required environment (usually from .env / compose):
#   POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_HOST
#   BACKUP_DIR (default /backups)
#   BACKUP_GPG_RECIPIENT  (preferred, public-key encryption)
#   or BACKUP_GPG_PASSPHRASE_FILE (symmetric fallback, mode 0600)
set -euo pipefail

: "${POSTGRES_DB:=apar}"
: "${POSTGRES_USER:=apar}"
: "${POSTGRES_HOST:=db}"
: "${POSTGRES_PORT:=5432}"
: "${BACKUP_DIR:=/backups}"
: "${BACKUP_RETENTION_DAYS:=30}"

if [ -z "${POSTGRES_PASSWORD:-}" ]; then
  echo "ERROR: POSTGRES_PASSWORD is not set" >&2
  exit 1
fi
if [ -z "${BACKUP_GPG_RECIPIENT:-}" ] && [ -z "${BACKUP_GPG_PASSPHRASE_FILE:-}" ]; then
  echo "ERROR: set BACKUP_GPG_RECIPIENT or BACKUP_GPG_PASSPHRASE_FILE" >&2
  exit 1
fi

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
umask 077

stamp="$(date -u +%Y%m%dT%H%M%SZ)"
out="$BACKUP_DIR/apar_${POSTGRES_DB}_${stamp}.dump.gpg"
tmp="$out.part"

export PGPASSWORD="$POSTGRES_PASSWORD"

encrypt() {
  if [ -n "${BACKUP_GPG_RECIPIENT:-}" ]; then
    gpg --batch --yes --trust-model always \
        --encrypt --recipient "$BACKUP_GPG_RECIPIENT" \
        --output "$tmp"
  else
    gpg --batch --yes --symmetric --cipher-algo AES256 \
        --passphrase-file "$BACKUP_GPG_PASSPHRASE_FILE" \
        --output "$tmp"
  fi
}

echo "[backup] dumping $POSTGRES_DB from $POSTGRES_HOST"
pg_dump \
  --host="$POSTGRES_HOST" \
  --port="$POSTGRES_PORT" \
  --username="$POSTGRES_USER" \
  --dbname="$POSTGRES_DB" \
  --format=custom \
  --compress=9 \
  --no-owner \
  --no-privileges \
  | encrypt

mv "$tmp" "$out"
# Store a relative filename so the checksum still verifies if the archive is
# copied to another backup directory or staging server.
(cd "$BACKUP_DIR" && sha256sum "$(basename "$out")") > "$out.sha256"

# Verify the archive can be read before reporting success. With public-key
# encryption the private key is held in escrow, so verify the packet structure
# here and rely on the quarterly restore drill for a full decode.
echo "[backup] verifying archive"
if [ -n "${BACKUP_GPG_RECIPIENT:-}" ]; then
  gpg --batch --quiet --list-packets "$out" > /dev/null
else
  gpg --batch --quiet --pinentry-mode loopback \
      --passphrase-file "$BACKUP_GPG_PASSPHRASE_FILE" \
      --decrypt "$out" | pg_restore --list > /dev/null
fi

chmod 600 "$out" "$out.sha256"
echo "[backup] wrote $out ($(du -h "$out" | cut -f1))"

find "$BACKUP_DIR" -maxdepth 1 -type f \
  \( -name 'apar_*.dump.gpg' -o -name 'apar_*.dump.gpg.sha256' \) \
  -mtime "+$BACKUP_RETENTION_DAYS" -delete

echo "[backup] done; retention ${BACKUP_RETENTION_DAYS} days"

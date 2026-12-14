#!/usr/bin/env bash
set -euo pipefail

cd /app

echo "[entrypoint] Applying database migrations"
python manage.py migrate --noinput

echo "[entrypoint] Collecting static files"
python manage.py collectstatic --noinput --clear

if [ "${SEED_DEMO:-0}" = "1" ]; then
  echo "[entrypoint] Seeding demo data (SEED_DEMO=1)"
  python manage.py seed_demo
fi

echo "[entrypoint] Starting: $*"
exec "$@"

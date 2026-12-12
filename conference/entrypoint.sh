#!/usr/bin/env bash
#
# Container entrypoint: wait for MySQL, apply migrations, collect static
# files, ensure reference data exists, then hand over to gunicorn.
#
set -euo pipefail

DB_HOST="${CONF_DB_HOST:-db}"
DB_PORT="${CONF_DB_PORT:-3306}"

echo "==> waiting for database at ${DB_HOST}:${DB_PORT}"
python - "$DB_HOST" "$DB_PORT" <<'PY'
import socket
import sys
import time

host, port = sys.argv[1], int(sys.argv[2])
for _ in range(60):
    try:
        with socket.create_connection((host, port), timeout=3):
            print("database is reachable")
            break
    except OSError:
        time.sleep(2)
else:
    raise SystemExit("database is not reachable")
PY

echo "==> applying migrations"
python manage.py migrate --noinput

echo "==> collecting static files"
python manage.py collectstatic --noinput

echo "==> ensuring groups, criteria and site content exist (idempotent)"
python manage.py setup_groups
python manage.py seed_criteria
python manage.py seed_content

echo "==> starting gunicorn"
exec gunicorn config.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers "${GUNICORN_WORKERS:-3}" \
    --timeout "${GUNICORN_TIMEOUT:-60}" \
    --access-logfile - \
    --error-logfile -

#!/usr/bin/env bash
#
# Container entrypoint: wait for MySQL, apply migrations, collect static
# files, ensure reference data exists, then hand over to daphne (ASGI).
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
# DatabaseCache quota counters require an explicit table outside the test runner.
python manage.py createcachetable security_rate_cache

echo "==> collecting static files"
python manage.py collectstatic --noinput

echo "==> ensuring groups, criteria and site content exist (idempotent)"
python manage.py setup_groups
python manage.py seed_criteria
python manage.py seed_content

echo "==> starting daphne (ASGI: HTTP + WebSocket)"
exec daphne -b 0.0.0.0 -p 8000 --proxy-headers config.asgi:application

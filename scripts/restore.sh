#!/usr/bin/env bash
#
# Restores a backup created by scripts/backup.sh on a (fresh) server.
#
#   scripts/restore.sh backup/20240101T000000Z [--force]
#
# Refuses to run when the db_data volume already contains data, unless
# --force is given (which WIPES that volume first).
#
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

usage() {
	echo "usage: $0 <backup-dir> [--force]" >&2
	exit 2
}

BACKUP_DIR="${1:-}"
[[ -n "${BACKUP_DIR}" ]] || usage
[[ -d "${BACKUP_DIR}" ]] || { echo "ERROR: backup directory not found: ${BACKUP_DIR}" >&2; exit 1; }
BACKUP_DIR="$(cd "${BACKUP_DIR}" && pwd)"

FORCE=0
for arg in "${@:2}"; do
	case "${arg}" in
		--force) FORCE=1 ;;
		*) usage ;;
	esac
done

for f in databases.sql caddy_data.tar.gz; do
	[[ -f "${BACKUP_DIR}/${f}" ]] || { echo "ERROR: ${f} missing in ${BACKUP_DIR}" >&2; exit 1; }
done

[[ -f .env ]] || { echo "ERROR: .env not found in project root." >&2; exit 1; }
set -a
# shellcheck disable=SC1091
source .env
set +a

DB_VOLUME="sbu_lapri_db_data"
CADDY_VOLUME="sbu_lapri_caddy_data"
MEDIA_VOLUME="sbu_lapri_media_data"

volume_has_data() {
	docker volume inspect "$1" >/dev/null 2>&1 || return 1
	local first
	first="$(docker run --rm -v "$1:/data:ro" alpine:3.20 sh -c 'ls -A /data 2>/dev/null | head -n1' || true)"
	[[ -n "${first}" ]]
}

wait_db_healthy() {
	local id state i
	id="$(docker compose ps -q db)"
	[[ -n "${id}" ]] || return 1
	for i in $(seq 1 90); do
		state="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "${id}" 2>/dev/null || echo unknown)"
		[[ "${state}" == "healthy" ]] && return 0
		sleep 2
	done
	return 1
}

if volume_has_data "${DB_VOLUME}"; then
	if [[ "${FORCE}" -ne 1 ]]; then
		echo "ERROR: volume ${DB_VOLUME} already contains data." >&2
		echo "       Refusing to restore over existing data." >&2
		echo "       Re-run with --force to wipe it and restore the backup." >&2
		exit 1
	fi
	echo "==> --force: stopping stack and wiping ${DB_VOLUME}"
	docker compose down
	docker volume rm "${DB_VOLUME}" >/dev/null
fi

echo "==> starting database"
docker compose up -d db
if ! wait_db_healthy; then
	echo "ERROR: database did not become healthy." >&2
	exit 1
fi

echo "==> restoring databases (dump already contains CREATE DATABASE / USE)"
docker compose exec -T db sh -c \
	'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -uroot' \
	< "${BACKUP_DIR}/databases.sql"

echo "==> restoring caddy_data volume (certificates)"
docker compose stop caddy >/dev/null 2>&1 || true
docker run --rm \
	-v "${CADDY_VOLUME}:/data" \
	-v "${BACKUP_DIR}:/backup:ro" \
	alpine:3.20 sh -c 'find /data -mindepth 1 -delete; tar xzf /backup/caddy_data.tar.gz -C /data'

if [[ -f "${BACKUP_DIR}/media_data.tar.gz" ]]; then
	echo "==> restoring uploaded site files (media volume)"
	docker volume create "${MEDIA_VOLUME}" >/dev/null
	docker run --rm \
		-v "${MEDIA_VOLUME}:/data" \
		-v "${BACKUP_DIR}:/backup:ro" \
		alpine:3.20 sh -c 'find /data -mindepth 1 -delete; tar xzf /backup/media_data.tar.gz -C /data'
fi

echo "==> starting all services"
docker compose up -d

echo
echo "Restore complete. Check with: docker compose ps && scripts/check.sh"

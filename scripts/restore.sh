#!/usr/bin/env bash
#
# Restores a backup created by scripts/backup.sh on a (fresh) server.
#
#   scripts/restore.sh backup/20240101T000000Z [--force]
#
# Refuses to overwrite any non-empty target volume without --force.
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

[[ ! -e "${BACKUP_DIR}/.incomplete" ]] || { echo "ERROR: incomplete backup." >&2; exit 1; }
for f in databases.sql caddy_data.tar.gz; do
	[[ -f "${BACKUP_DIR}/${f}" && -s "${BACKUP_DIR}/${f}" ]] || { echo "ERROR: ${f} missing or empty in ${BACKUP_DIR}" >&2; exit 1; }
done

# Validate all inputs before stopping services or deleting any volume.
if [[ -f "${BACKUP_DIR}/SHA256SUMS" ]]; then
	(
		cd "${BACKUP_DIR}"
		expected=(databases.sql caddy_data.tar.gz)
		[[ ! -f media_data.tar.gz ]] || expected+=(media_data.tar.gz)
		actual="$(sha256sum "${expected[@]}")"
		[[ "${actual}" == "$(<SHA256SUMS)" ]] || { echo "ERROR: backup checksum mismatch." >&2; exit 1; }
	)
else
	echo "WARNING: legacy backup without checksums; verify its origin and SQL completeness." >&2
fi
tar tzf "${BACKUP_DIR}/caddy_data.tar.gz" >/dev/null
if [[ -f "${BACKUP_DIR}/media_data.tar.gz" ]]; then
	tar tzf "${BACKUP_DIR}/media_data.tar.gz" >/dev/null
fi

[[ -f .env ]] || { echo "ERROR: .env not found in project root." >&2; exit 1; }
set -a
# shellcheck disable=SC1091
source .env
set +a

DB_VOLUME="sbu_lapri_db_data"
CADDY_VOLUME="sbu_lapri_caddy_data"
MEDIA_VOLUME="sbu_lapri_media_data"

wait_db_healthy() {
	local id state i
	id="$(docker compose ps -q db)"
	[[ -n "${id}" ]] || return 1
	for ((i=0; i<90; i++)); do
		state="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "${id}" 2>/dev/null || echo unknown)"
		[[ "${state}" == "healthy" ]] && return 0
		sleep 2
	done
	return 1
}

volumes="$(docker volume ls --format '{{.Name}}')"
targets=("${DB_VOLUME}" "${CADDY_VOLUME}")
[[ ! -f "${BACKUP_DIR}/media_data.tar.gz" ]] || targets+=("${MEDIA_VOLUME}")
for volume in "${targets[@]}"; do
	grep -Fxq "${volume}" <<<"${volumes}" || continue
	# A failed probe must abort, not masquerade as an empty volume.
	contents="$(docker run --rm -v "${volume}:/data:ro" alpine:3.20 ls -A /data)"
	if [[ -n "${contents}" && "${FORCE}" -ne 1 ]]; then
		echo "ERROR: volume ${volume} already contains data. Overwriting requires --force." >&2
		exit 1
	fi
done

if [[ "${FORCE}" -eq 1 ]]; then
	echo "==> --force: stopping stack before restore"
	docker compose down
	if grep -Fxq "${DB_VOLUME}" <<<"${volumes}"; then
		docker volume rm "${DB_VOLUME}" >/dev/null
	fi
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
docker compose stop caddy >/dev/null
docker run --rm \
	-v "${CADDY_VOLUME}:/data" \
	-v "${BACKUP_DIR}:/backup:ro" \
	alpine:3.20 sh -c 'find /data -mindepth 1 -delete && tar xzf /backup/caddy_data.tar.gz -C /data'

if [[ -f "${BACKUP_DIR}/media_data.tar.gz" ]]; then
	echo "==> restoring uploaded site files (media volume)"
	docker volume create "${MEDIA_VOLUME}" >/dev/null
	docker run --rm \
		-v "${MEDIA_VOLUME}:/data" \
		-v "${BACKUP_DIR}:/backup:ro" \
		alpine:3.20 sh -c 'find /data -mindepth 1 -delete && tar xzf /backup/media_data.tar.gz -C /data'
fi

echo "==> starting all services"
docker compose up -d

echo
echo "Restore complete. Check with: docker compose ps && scripts/check.sh"

#!/usr/bin/env bash
#
# Creates backup/<UTC timestamp>/ with:
#   databases.sql       logical dump of BOTH databases
#   caddy_data.tar.gz   the caddy_data volume (certificates)
#   project.tar.gz      the project folder (excluding backups, .git and .venv)
#   SHA256SUMS          checksums of the files used during restore
#
set -euo pipefail
umask 077

cd "$(dirname "${BASH_SOURCE[0]}")/.."

[[ -f .env ]] || { echo "ERROR: .env not found; run scripts/init-env.sh first." >&2; exit 1; }
set -a
# shellcheck disable=SC1091
source .env
set +a

command -v docker >/dev/null 2>&1 || { echo "ERROR: docker not found." >&2; exit 1; }

if ! docker compose ps -q db | grep -q .; then
	echo "ERROR: db container is not running (docker compose up -d db)." >&2
	exit 1
fi

TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP_DIR="backup/${TIMESTAMP}"
ROOT_DIR="$(pwd)"
mkdir -p backup
# A second invocation in the same second must not truncate a good backup.
mkdir "${BACKUP_DIR}"
touch "${BACKUP_DIR}/.incomplete"

echo "==> dumping both databases"
# Credentials are read INSIDE the container from its own environment; they
# never appear on the host command line or in the host process list.
docker compose exec -T db sh -c \
	'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysqldump -uroot --single-transaction --routines --triggers --databases "$MYSQL_DATABASE" "$CONF_DB_NAME"' \
	> "${BACKUP_DIR}/databases.sql"
[[ -s "${BACKUP_DIR}/databases.sql" ]] || { echo "ERROR: empty database dump." >&2; exit 1; }

echo "==> archiving caddy_data volume (certificates)"
volumes="$(docker volume ls --format '{{.Name}}')"
grep -Fxq sbu_lapri_caddy_data <<<"${volumes}" || { echo "ERROR: certificate volume missing." >&2; exit 1; }
docker run --rm \
	-v sbu_lapri_caddy_data:/data:ro \
	-v "${ROOT_DIR}/${BACKUP_DIR}:/backup" \
	alpine:3.20 sh -c 'tar czf /backup/caddy_data.tar.gz -C /data .'

echo "==> archiving uploaded site files (media volume)"
if grep -Fxq sbu_lapri_media_data <<<"${volumes}"; then
	docker run --rm \
		-v sbu_lapri_media_data:/data:ro \
		-v "${ROOT_DIR}/${BACKUP_DIR}:/backup" \
		alpine:3.20 sh -c 'tar czf /backup/media_data.tar.gz -C /data .'
else
	echo "media volume not found; skipping (nothing uploaded yet)."
fi

echo "==> archiving project folder"
tar czf "${BACKUP_DIR}/project.tar.gz" \
	--exclude='./backup' \
	--exclude='./.git' \
	--exclude='.venv' \
	-C . .

(
	cd "${BACKUP_DIR}"
	sha256sum -- databases.sql *_data.tar.gz > SHA256SUMS
	rm .incomplete
)

echo
echo "Backup complete:"
echo "  ${ROOT_DIR}/${BACKUP_DIR}/databases.sql"
echo "  ${ROOT_DIR}/${BACKUP_DIR}/caddy_data.tar.gz"
echo "  ${ROOT_DIR}/${BACKUP_DIR}/media_data.tar.gz (if present)"
echo "  ${ROOT_DIR}/${BACKUP_DIR}/project.tar.gz"
echo "  ${ROOT_DIR}/${BACKUP_DIR}/SHA256SUMS"
echo
echo "NOTE: the backup contains .env and database contents - keep it private."

#!/usr/bin/env bash
#
# Creates .env from .env.example and fills every __GENERATE__ password
# with a strong random value. Refuses to overwrite an existing .env.
#
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [[ -e .env || -L .env ]]; then
	echo "ERROR: .env already exists - refusing to overwrite it." >&2
	echo "       Delete it manually if you really want to regenerate." >&2
	exit 1
fi

[[ -f .env.example ]] || { echo "ERROR: .env.example not found." >&2; exit 1; }
command -v openssl >/dev/null 2>&1 || { echo "ERROR: openssl not found." >&2; exit 1; }

# Publish a complete private file in one step. Failed generation must not
# leave an empty password or block a retry with a partially written .env.
umask 077
tmp="$(mktemp .env.tmp.XXXXXXXX)"
trap 'rm -f "${tmp}"' EXIT
while IFS= read -r line || [[ -n "${line}" ]]; do
	key="${line%%=*}"
	case "${key}" in
		DB_PASSWORD|DB_ROOT_PASSWORD|CONF_DB_PASSWORD|CONF_SECRET_KEY)
			value="$(openssl rand -hex 32)"
			[[ "${value}" =~ ^[0-9a-f]{64}$ ]] || exit 1
			printf '%s=%s\n' "${key}" "${value}" ;;
		*) printf '%s\n' "${line}" ;;
	esac
done < .env.example > "${tmp}"
for key in DB_PASSWORD DB_ROOT_PASSWORD CONF_DB_PASSWORD CONF_SECRET_KEY; do
	[[ "$(grep -c "^${key}=" "${tmp}")" == 1 ]] || { echo "ERROR: missing or duplicate ${key}." >&2; exit 1; }
done
ln -T "${tmp}" .env

echo "OK: .env created (mode 600)."
echo "    Generated random values for DB_PASSWORD, DB_ROOT_PASSWORD,"
echo "    CONF_DB_PASSWORD and CONF_SECRET_KEY."
echo "    Review DOMAIN / ACME / SMTP settings in .env, then run:"
echo "      docker compose up -d --build"

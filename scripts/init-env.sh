#!/usr/bin/env bash
#
# Creates .env from .env.example and fills every __GENERATE__ password
# with a strong random value. Refuses to overwrite an existing .env.
#
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [[ -e .env ]]; then
	echo "ERROR: .env already exists - refusing to overwrite it." >&2
	echo "       Delete it manually if you really want to regenerate." >&2
	exit 1
fi

[[ -f .env.example ]] || { echo "ERROR: .env.example not found." >&2; exit 1; }
command -v openssl >/dev/null 2>&1 || { echo "ERROR: openssl not found." >&2; exit 1; }

cp .env.example .env
chmod 600 .env

gen_password() {
	# 32 chars, alphanumeric only: safe for .env, SQL and shell.
	openssl rand -base64 96 | tr -dc 'A-Za-z0-9' | head -c 32
}

set_var() {
	local key="$1" value="$2"
	sed -i "s|^${key}=.*|${key}=${value}|" .env
	grep -qx "${key}=${value}" .env || { echo "ERROR: failed to set ${key} in .env" >&2; exit 1; }
}

for key in DB_PASSWORD DB_ROOT_PASSWORD CONF_DB_PASSWORD; do
	set_var "${key}" "$(gen_password)"
done

# Django SECRET_KEY: hex so it is safe inside sed/shell and .env.
set_var "CONF_SECRET_KEY" "$(openssl rand -hex 32)"

echo "OK: .env created (mode 600)."
echo "    Generated random values for DB_PASSWORD, DB_ROOT_PASSWORD,"
echo "    CONF_DB_PASSWORD and CONF_SECRET_KEY."
echo "    Review DOMAIN / ACME / SMTP settings in .env, then run:"
echo "      docker compose up -d --build"

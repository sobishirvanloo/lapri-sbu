#!/usr/bin/env bash
#
# Creates the second database, its own user and its privileges.
#
# Runs automatically ONCE, when the db_data volume is empty
# (official MySQL entrypoint only executes /docker-entrypoint-initdb.d/*
# on first initialization).
#
# Manual run on an existing volume:
#   docker compose exec -T db bash -c 'bash /docker-entrypoint-initdb.d/01-conference.sh'
#
set -euo pipefail

: "${MYSQL_ROOT_PASSWORD:?MYSQL_ROOT_PASSWORD is required}"
: "${CONF_DB_NAME:?CONF_DB_NAME is required}"
: "${CONF_DB_USER:?CONF_DB_USER is required}"
: "${CONF_DB_PASSWORD:?CONF_DB_PASSWORD is required}"

MYSQL_PWD="${MYSQL_ROOT_PASSWORD}" mysql --protocol=socket -uroot <<-EOSQL
	CREATE DATABASE IF NOT EXISTS \`${CONF_DB_NAME}\`
		CHARACTER SET utf8mb4
		COLLATE utf8mb4_unicode_ci;

	CREATE USER IF NOT EXISTS '${CONF_DB_USER}'@'%'
		IDENTIFIED BY '${CONF_DB_PASSWORD}';
	ALTER USER '${CONF_DB_USER}'@'%'
		IDENTIFIED BY '${CONF_DB_PASSWORD}';

	GRANT ALL PRIVILEGES ON \`${CONF_DB_NAME}\`.* TO '${CONF_DB_USER}'@'%';

	FLUSH PRIVILEGES;
EOSQL

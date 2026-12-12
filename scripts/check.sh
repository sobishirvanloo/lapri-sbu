#!/usr/bin/env bash
#
# Acceptance checks for the sbu-lapri stack. Prints PASS/FAIL per check.
#
# Env switches:
#   SKIP_HTTPS=1        skip curl checks (no DNS / no certificate yet)
#   RUN_RESTORE_TEST=0  skip the destructive backup+restore test
#   CHECK_RESOLVE_IP=x  IP used by curl --resolve (default 127.0.0.1)
#   CHECK_INSECURE=1    curl -k (staging CA / self-signed test)
#   CHECK_CA_FILE=...   curl --cacert (staging CA chain file)
#
set -uo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

PASS=0
FAIL=0
SKIP=0
pass() { printf 'PASS  %s\n' "$*"; PASS=$((PASS + 1)); }
fail() { printf 'FAIL  %s\n' "$*"; FAIL=$((FAIL + 1)); }
skip() { printf 'SKIP  %s\n' "$*"; SKIP=$((SKIP + 1)); }

[[ -f .env ]] || { echo "ERROR: .env not found; run scripts/init-env.sh first." >&2; exit 1; }
set -a
# shellcheck disable=SC1091
source .env
set +a
: "${DOMAIN:?DOMAIN is not set in .env}"

RESOLVE_IP="${CHECK_RESOLVE_IP:-127.0.0.1}"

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

root_sql() {
	docker compose exec -T db bash -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -uroot -N -B' <<<"$1"
}

# $1 = env var holding username, $2 = env var holding password, $3 = SQL
user_sql() {
	docker compose exec -T db bash -c "MYSQL_PWD=\"\$$2\" exec mysql -u\"\$$1\" -N -B" <<<"$3"
}

echo "################ 1. docker compose config ################"
if config_out="$(docker compose config -q 2>&1)"; then
	if grep -qiE 'is not set|not set\. Defaulting' <<<"${config_out}"; then
		fail "compose config: unset variables detected: ${config_out}"
	else
		pass "docker compose config succeeds, no unset variables"
	fi
else
	fail "docker compose config failed: ${config_out}"
fi

echo
echo "################ 2. services up, db healthy ################"
if docker compose up -d --remove-orphans >/dev/null 2>&1; then
	pass "docker compose up -d"
else
	fail "docker compose up -d"
fi

if wait_db_healthy; then
	pass "db healthcheck = healthy"
else
	fail "db did not become healthy"
fi

running="$(docker compose ps --services --status running 2>/dev/null || true)"
if grep -qx 'caddy' <<<"${running}"; then
	pass "caddy is running"
else
	fail "caddy is not running"
fi
if grep -qx 'conference' <<<"${running}"; then
	pass "conference is running"
else
	fail "conference is not running"
fi

echo
echo "################ 3. databases, users, charset ################"
if root_sql "SHOW DATABASES;" | grep -qx "${DB_NAME}"; then
	pass "database ${DB_NAME} exists"
else
	fail "database ${DB_NAME} missing"
fi
if root_sql "SHOW DATABASES;" | grep -qx "${CONF_DB_NAME}"; then
	pass "database ${CONF_DB_NAME} exists"
else
	fail "database ${CONF_DB_NAME} missing"
fi

main_dbs="$(user_sql MYSQL_USER MYSQL_PASSWORD 'SHOW DATABASES;' || true)"
if grep -qx "${DB_NAME}" <<<"${main_dbs}" && ! grep -qx "${CONF_DB_NAME}" <<<"${main_dbs}"; then
	pass "${DB_USER} sees only ${DB_NAME}"
else
	fail "${DB_USER} database visibility is wrong: $(tr '\n' ' ' <<<"${main_dbs}")"
fi

conf_dbs="$(user_sql CONF_DB_USER CONF_DB_PASSWORD 'SHOW DATABASES;' || true)"
if grep -qx "${CONF_DB_NAME}" <<<"${conf_dbs}" && ! grep -qx "${DB_NAME}" <<<"${conf_dbs}"; then
	pass "${CONF_DB_USER} sees only ${CONF_DB_NAME}"
else
	fail "${CONF_DB_USER} database visibility is wrong: $(tr '\n' ' ' <<<"${conf_dbs}")"
fi

charsets="$(root_sql "SELECT SCHEMA_NAME, DEFAULT_CHARACTER_SET_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME IN ('${DB_NAME}','${CONF_DB_NAME}');" || true)"
if grep -q "	utf8mb4" <<<"${charsets}" && [[ "$(grep -c 'utf8mb4' <<<"${charsets}")" -eq 2 ]]; then
	pass "both databases use utf8mb4"
else
	fail "charset check failed: $(tr '\n' ' ' <<<"${charsets}")"
fi

echo
echo "################ 4. port 3306 not published ################"
if docker compose port db 3306 >/dev/null 2>&1; then
	fail "port 3306 is published on the host"
else
	pass "port 3306 is not published on the host"
fi
if command -v ss >/dev/null 2>&1; then
	if ss -H -ltn 'sport = :3306' 2>/dev/null | grep -q .; then
		fail "something listens on host port 3306"
	else
		pass "nothing listens on host port 3306 (ss)"
	fi
else
	skip "ss not installed"
fi

echo
echo "################ 5. HTTP -> HTTPS and pages ################"
if [[ "${SKIP_HTTPS:-0}" == "1" ]]; then
	skip "HTTPS checks disabled (SKIP_HTTPS=1)"
else
	curl_tls=(-s)
	[[ "${CHECK_INSECURE:-0}" == "1" ]] && curl_tls+=(-k)
	[[ -n "${CHECK_CA_FILE:-}" ]] && curl_tls+=(--cacert "${CHECK_CA_FILE}")

	http_code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 \
		--resolve "${DOMAIN}:80:${RESOLVE_IP}" "http://${DOMAIN}/" || true)"
	if [[ "${http_code}" =~ ^30[1278]$ ]]; then
		pass "http://${DOMAIN} redirects (${http_code})"
	else
		fail "http://${DOMAIN} did not redirect (code: ${http_code:-none})"
	fi

	main_page="$(curl "${curl_tls[@]}" --max-time 20 \
		--resolve "${DOMAIN}:443:${RESOLVE_IP}" "https://${DOMAIN}/" || true)"
	if grep -qi '<!DOCTYPE html>' <<<"${main_page}" && grep -qi '<title>' <<<"${main_page}"; then
		pass "https://${DOMAIN} serves the placeholder page"
	else
		fail "https://${DOMAIN} did not serve the placeholder page"
	fi

	conf_page="$(curl "${curl_tls[@]}" --max-time 20 \
		--resolve "conference.${DOMAIN}:443:${RESOLVE_IP}" "https://conference.${DOMAIN}/" || true)"
	if grep -q 'کنفرانس اپتیک و فوتونیک ایران' <<<"${conf_page}" \
		&& grep -q 'ورود داوران' <<<"${conf_page}"; then
		pass "https://conference.${DOMAIN} serves the conference landing page"
	else
		fail "https://conference.${DOMAIN} did not serve the conference landing page"
	fi

	landing_css_code="$(curl "${curl_tls[@]}" -s -o /dev/null -w '%{http_code}' --max-time 20 \
		--resolve "conference.${DOMAIN}:443:${RESOLVE_IP}" \
		"https://conference.${DOMAIN}/assets/css/style.css" || true)"
	if [[ "${landing_css_code}" == "200" ]]; then
		pass "/assets/css/style.css is served statically (200)"
	else
		fail "/assets/css/style.css not served (code: ${landing_css_code:-none})"
	fi

	# --- Conference application (Django behind Caddy) ----------------------
	app_wait=0
	until [[ "${app_wait}" -ge 45 ]]; do
		app_code="$(curl "${curl_tls[@]}" -s -o /dev/null -w '%{http_code}' --max-time 10 \
			--resolve "conference.${DOMAIN}:443:${RESOLVE_IP}" \
			"https://conference.${DOMAIN}/reviewer/login/" || true)"
		[[ "${app_code}" == "200" ]] && break
		app_wait=$((app_wait + 3))
		sleep 3
	done
	if [[ "${app_code}" == "200" ]]; then
		pass "/reviewer/login/ is served by the conference app (200)"
	else
		fail "/reviewer/login/ not served (code: ${app_code:-none})"
	fi

	student_code="$(curl "${curl_tls[@]}" -s -o /dev/null -w '%{http_code}' --max-time 20 \
		--resolve "conference.${DOMAIN}:443:${RESOLVE_IP}" \
		"https://conference.${DOMAIN}/student/login/" || true)"
	if [[ "${student_code}" == "200" ]]; then
		pass "/student/login/ is served by the conference app (200)"
	else
		fail "/student/login/ not served (code: ${student_code:-none})"
	fi

	creator_code="$(curl "${curl_tls[@]}" -s -o /dev/null -w '%{http_code}' --max-time 20 \
		--resolve "conference.${DOMAIN}:443:${RESOLVE_IP}" \
		"https://conference.${DOMAIN}/creator/login/" || true)"
	if [[ "${creator_code}" == "200" ]]; then
		pass "/creator/login/ is served by the conference app (200)"
	else
		fail "/creator/login/ not served (code: ${creator_code:-none})"
	fi

	admin_code="$(curl "${curl_tls[@]}" -s -o /dev/null -w '%{http_code}' --max-time 20 \
		--resolve "conference.${DOMAIN}:443:${RESOLVE_IP}" \
		"https://conference.${DOMAIN}/admin/" || true)"
	if [[ "${admin_code}" == "404" ]]; then
		pass "/admin/ is disabled (404)"
	else
		fail "/admin/ should be 404 (code: ${admin_code:-none})"
	fi

	static_code="$(curl "${curl_tls[@]}" -s -o /dev/null -w '%{http_code}' --max-time 20 \
		--resolve "conference.${DOMAIN}:443:${RESOLVE_IP}" \
		"https://conference.${DOMAIN}/_static/css/app.css" || true)"
	if [[ "${static_code}" == "200" ]]; then
		pass "/_static/ is served through the app (200)"
	else
		fail "/_static/css/app.css not served (code: ${static_code:-none})"
	fi
fi

echo
echo "################ 6. caddy validate + add-subdomain ################"
if docker compose exec -T caddy caddy validate \
	--adapter caddyfile --config /etc/caddy/Caddyfile >/dev/null 2>&1; then
	pass "caddy validate"
else
	fail "caddy validate"
fi

if ./scripts/add-subdomain.sh test web 8080 >/dev/null 2>&1 && [[ -f sites/test.caddy ]]; then
	pass "add-subdomain.sh creates a valid site file and reloads"
else
	fail "add-subdomain.sh failed"
fi
rm -f sites/test.caddy
docker compose exec -T caddy caddy reload \
	--adapter caddyfile --config /etc/caddy/Caddyfile >/dev/null 2>&1 || true

echo
echo "################ 7. backup + restore round trip ################"
if [[ "${RUN_RESTORE_TEST:-1}" == "0" ]]; then
	skip "restore test disabled (RUN_RESTORE_TEST=0)"
else
	root_sql "CREATE TABLE IF NOT EXISTS \`${DB_NAME}\`._check_marker (id INT PRIMARY KEY, note VARCHAR(32));" >/dev/null
	root_sql "REPLACE INTO \`${DB_NAME}\`._check_marker (id, note) VALUES (1, 'main-ok');" >/dev/null
	root_sql "CREATE TABLE IF NOT EXISTS \`${CONF_DB_NAME}\`._check_marker (id INT PRIMARY KEY, note VARCHAR(32));" >/dev/null
	root_sql "REPLACE INTO \`${CONF_DB_NAME}\`._check_marker (id, note) VALUES (1, 'conf-ok');" >/dev/null

	if ./scripts/backup.sh >/dev/null 2>&1; then
		pass "backup.sh completed"
		LATEST="$(ls -1d backup/*/ 2>/dev/null | sort | tail -n1)"
		if [[ -n "${LATEST}" ]] && ./scripts/restore.sh "${LATEST}" --force >/dev/null 2>&1; then
			if wait_db_healthy; then
				pass "restore.sh completed and db is healthy"
				m1="$(root_sql "SELECT note FROM \`${DB_NAME}\`._check_marker WHERE id=1;" || true)"
				m2="$(root_sql "SELECT note FROM \`${CONF_DB_NAME}\`._check_marker WHERE id=1;" || true)"
				[[ "${m1}" == "main-ok" ]] && pass "marker row survived in ${DB_NAME}" || fail "marker row lost in ${DB_NAME}"
				[[ "${m2}" == "conf-ok" ]] && pass "marker row survived in ${CONF_DB_NAME}" || fail "marker row lost in ${CONF_DB_NAME}"
				root_sql "DROP TABLE IF EXISTS \`${DB_NAME}\`._check_marker;" >/dev/null
				root_sql "DROP TABLE IF EXISTS \`${CONF_DB_NAME}\`._check_marker;" >/dev/null
			else
				fail "db not healthy after restore"
			fi
		else
			fail "restore.sh failed"
		fi
	else
		fail "backup.sh failed"
	fi
fi

echo
echo "################ 8. secrets hygiene ################"
if grep -qx '.env' .gitignore 2>/dev/null; then
	pass ".env is listed in .gitignore"
else
	fail ".env is not listed in .gitignore"
fi

if git rev-parse --git-dir >/dev/null 2>&1; then
	if git ls-files --error-unmatch .env >/dev/null 2>&1; then
		fail ".env is tracked by git"
	else
		pass ".env is not tracked by git"
	fi
	leak=0
	for var in DB_PASSWORD DB_ROOT_PASSWORD CONF_DB_PASSWORD; do
		val="${!var:-}"
		[[ -n "${val}" ]] || continue
		if git grep -qF -- "${val}" -- . ':!backup' 2>/dev/null; then
			leak=1
		fi
	done
	[[ "${leak}" -eq 0 ]] && pass "no secret from .env appears in git-tracked files" || fail "a secret from .env appears in a git-tracked file"
else
	skip "not a git repository (tracked-secret check skipped)"
fi

echo
echo "=================================================="
echo "PASS: ${PASS}   FAIL: ${FAIL}   SKIP: ${SKIP}"
echo "=================================================="
[[ "${FAIL}" -eq 0 ]]

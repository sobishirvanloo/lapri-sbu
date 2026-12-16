#!/usr/bin/env bash
#
# نصب تعاملی و یک‌مرحله‌ای سامانه.
#
#   ./scripts/install.sh
#
# این اسکریپت پیش‌نیازها را بررسی می‌کند، دامنه و رمزها را می‌پرسد، .env را
# می‌سازد، سرویس‌ها را بالا می‌آورد، منتظر آماده شدن برنامه می‌ماند و در پایان
# حساب سوپرادمین را می‌سازد.
#
# نصب روی نصب موجود را رد می‌کند (وجود .env یا هر یک از volumeها). برای
# ارتقا/انتقال از scripts/backup.sh و scripts/restore.sh استفاده کنید.
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT}"

VOLUMES=(sbu_lapri_db_data sbu_lapri_caddy_data sbu_lapri_caddy_config sbu_lapri_media_data)
REQUIRED_ENV_KEYS=(
	DOMAIN TLS_ISSUER ACME_CA ACME_EMAIL
	DB_NAME DB_USER DB_PASSWORD DB_ROOT_PASSWORD
	CONF_DB_NAME CONF_DB_USER CONF_DB_PASSWORD CONF_SECRET_KEY
)

DB_IDENT_RE='^[A-Za-z0-9_]{1,32}$'
DB_PASS_RE='^[A-Za-z0-9._~=+-]{16,64}$'
DOMAIN_RE='^([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}$'
EMAIL_RE='^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}$'
USERNAME_RE='^[A-Za-z0-9_.@+-]{3,150}$'

NONINTERACTIVE=0
PASSWORD_STDIN=0
BUILD=1
SKIP_DNS=0
SKIP_HTTPS=0
ADMIN_PASSWORD_FROM_STDIN=""

DOMAIN=""
TLS_ISSUER=""
ACME_EMAIL=""
ACME_CA=""
USE_STAGING=0
CONF_DB_NAME=""
CONF_DB_USER=""
CONF_DB_PASSWORD=""
ADMIN_USER=""
ADMIN_EMAIL=""
ADMIN_PASSWORD=""
CONF_SMTP_HOST=""
CONF_SMTP_PORT="587"
CONF_SMTP_USER=""
CONF_SMTP_PASSWORD=""
CONF_DEFAULT_FROM_EMAIL=""
CONF_SMTP_USE_TLS="1"
CONF_SMTP_USE_SSL="0"

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
info() { printf '%s\n' "$*"; }
hr() { printf '%s\n' '---------------------------------------------------------------------------'; }

cleanup() {
	[[ -n "${TMP_ENV:-}" && -e "${TMP_ENV:-}" ]] && rm -f "${TMP_ENV}"
	trap - EXIT INT TERM
}
trap cleanup EXIT
trap 'exit 130' INT TERM

usage() {
	cat <<'EOF'
نصب تعاملی:

  ./scripts/install.sh

گزینه‌ها (برای نصب غیرتعاملی/CI؛ همراه --yes):

  --domain HOST            دامنهٔ اصلی، بدون https:// و بدون / انتهایی
  --acme-email ADDR        ایمیل ACME (اختیاری)
  --tls acme|internal      نوع گواهی (پیش‌فرض: acme)
  --staging                استفاده از CA آزمایشی Let's Encrypt
  --db-name NAME           نام دیتابیس کنفرانس (پیش‌فرض: conference)
  --db-user NAME           کاربر دیتابیس کنفرانس (پیش‌فرض: conference)
  --admin-user NAME        نام کاربری سوپرادمین
  --admin-email ADDR       ایمیل سوپرادمین (اختیاری)
  --password-stdin         رمز سوپرادمین را از اولین خط stdin بخوانید
  --no-build               بدون build ایمیج (وقتی ایمیج از قبل ساخته شده)
  --skip-dns-check         بدون بررسی رکورد DNS
  --skip-https-check       بدون بررسی نهایی HTTPS
  --yes                    بدون پرسش؛ همهٔ مقادیر لازم باید داده شوند
  -h, --help               همین راهنما
EOF
}

while [[ $# -gt 0 ]]; do
	case "$1" in
		--domain) DOMAIN="${2-}"; shift 2 ;;
		--domain=*) DOMAIN="${1#*=}"; shift ;;
		--acme-email) ACME_EMAIL="${2-}"; shift 2 ;;
		--acme-email=*) ACME_EMAIL="${1#*=}"; shift ;;
		--tls) TLS_ISSUER="${2-}"; shift 2 ;;
		--tls=*) TLS_ISSUER="${1#*=}"; shift ;;
		--staging) USE_STAGING=1; shift ;;
		--db-name) CONF_DB_NAME="${2-}"; shift 2 ;;
		--db-name=*) CONF_DB_NAME="${1#*=}"; shift ;;
		--db-user) CONF_DB_USER="${2-}"; shift 2 ;;
		--db-user=*) CONF_DB_USER="${1#*=}"; shift ;;
		--admin-user) ADMIN_USER="${2-}"; shift 2 ;;
		--admin-user=*) ADMIN_USER="${1#*=}"; shift ;;
		--admin-email) ADMIN_EMAIL="${2-}"; shift 2 ;;
		--admin-email=*) ADMIN_EMAIL="${1#*=}"; shift ;;
		--password-stdin) PASSWORD_STDIN=1; shift ;;
		--no-build) BUILD=0; shift ;;
		--skip-dns-check) SKIP_DNS=1; shift ;;
		--skip-https-check) SKIP_HTTPS=1; shift ;;
		--yes|-y) NONINTERACTIVE=1; shift ;;
		-h|--help) usage; exit 0 ;;
		*) die "گزینهٔ ناشناخته: $1 (برای راهنما: --help)" ;;
	esac
done

# ---------------------------------------------------------------------------
# ۱) پیش‌نیازهای سامانه
# ---------------------------------------------------------------------------
[[ "${EUID}" -ne 0 ]] && info "توجه: با کاربر غیر root اجرا می‌شود؛ باید عضو گروه docker باشید." || true

command -v docker >/dev/null 2>&1 || die "docker نصب نیست. اول Docker Engine را نصب کنید."
docker compose version >/dev/null 2>&1 || die "Docker Compose plugin (docker compose) موجود نیست."
docker info >/dev/null 2>&1 || die "دسترسی به Docker daemon نیست (کاربر را به گروه docker اضافه کنید یا با sudo اجرا کنید)."
for bin in openssl grep sed awk mktemp chmod df curl; do
	command -v "${bin}" >/dev/null 2>&1 || die "دستور ${bin} پیدا نشد."
done

port_busy() {
	local port="$1"
	if command -v ss >/dev/null 2>&1; then
		[[ -n "$(ss -ltnH "sport = :${port}" 2>/dev/null || true)" ]]
	elif command -v netstat >/dev/null 2>&1; then
		netstat -ltn 2>/dev/null | grep -qE "[:.]${port}[[:space:]]"
	else
		return 1
	fi
}
for port in 80 443; do
	port_busy "${port}" && die "پورت ${port} در حال استفاده است. سرویس دیگری (nginx/apache/...) را متوقف کنید."
done

[[ -e .env || -L .env ]] && die ".env از قبل وجود دارد؛ این اسکریپت نصب تازه است. برای ارتقا از README بخش «به‌روزرسانی» و برای بازیابی از scripts/restore.sh استفاده کنید."
[[ -f .env.example ]] || die ".env.example پیدا نشد."

existing_volumes=()
for vol in "${VOLUMES[@]}"; do
	if docker volume inspect "${vol}" >/dev/null 2>&1; then
		existing_volumes+=("${vol}")
	fi
done
if [[ ${#existing_volumes[@]} -gt 0 ]]; then
	printf 'ERROR: این volumeها از قبل وجود دارند و ممکن است داده داشته باشند:\n' >&2
	printf '       %s\n' "${existing_volumes[@]}" >&2
	printf '       نصب تازه روی دادهٔ موجود مجاز نیست.\n' >&2
	printf '       برای نصب مجدد فقط در محیط دورریختنی:\n' >&2
	printf '         docker volume rm %s\n' "${existing_volumes[*]}" >&2
	printf '       برای انتقال سرور: scripts/backup.sh و scripts/restore.sh (بخش «مهاجرت به سرور جدید»).\n' >&2
	exit 1
fi

avail_kb="$(df -Pk "${ROOT}" | awk 'NR==2 {print $4}')"
if [[ -n "${avail_kb}" && "${avail_kb}" -lt 3145728 ]]; then
	info "هشدار: فضای آزاد دیسک کمتر از ۳ گیگابایت است (${avail_kb}KB)."
fi

# ---------------------------------------------------------------------------
# ۲) پرسش‌ها
# ---------------------------------------------------------------------------
ask() { # ask VAR "پرسش" "پیش‌فرض"
	local __var="$1" question="$2" default="${3-}" answer
	while :; do
		if [[ -n "${default}" ]]; then
			printf '%s [%s]: ' "${question}" "${default}"
		else
			printf '%s: ' "${question}"
		fi
		if ! IFS= read -r answer; then die "ورودی پایان یافت؛ پرسش‌ها ناقص ماند."; fi
		answer="${answer:-${default}}"
		if [[ -n "${answer}" ]]; then
			printf -v "${__var}" '%s' "${answer}"
			return 0
		fi
		info "  این مقدار لازم است."
	done
}

ask_optional() { # ask_optional VAR "پرسش"
	local __var="$1" question="$2" answer
	printf '%s: ' "${question}"
	if ! IFS= read -r answer; then die "ورودی پایان یافت؛ پرسش‌ها ناقص ماند."; fi
	printf -v "${__var}" '%s' "${answer}"
}

ask_secret() { # ask_secret VAR "برچسب" [حداقل طول]
	local __var="$1" label="$2" min="${3:-16}" first second
	while :; do
		printf '%s: ' "${label}"
		if ! IFS= read -rs first; then die "ورودی پایان یافت؛ پرسش‌ها ناقص ماند."; fi
		printf '\n'
		printf 'تکرار %s: ' "${label}"
		if ! IFS= read -rs second; then die "ورودی پایان یافت؛ پرسش‌ها ناقص ماند."; fi
		printf '\n'
		if [[ "${first}" != "${second}" ]]; then
			info "  دو مقدار یکسان نیستند؛ دوباره وارد کنید."
			continue
		fi
		if [[ ${#first} -lt ${min} ]]; then
			info "  حداقل ${min} کاراکتر لازم است."
			continue
		fi
		printf -v "${__var}" '%s' "${first}"
		return 0
	done
}

gen() { openssl rand -hex "$1"; }

normalize_domain() { # حذف پروتکل/مسیر و lowercase
	local value="$1"
	value="${value#http://}"; value="${value#https://}"
	value="${value%%/*}"
	value="${value%.}"
	printf '%s' "${value,,}"
}

validate_domain() {
	DOMAIN="$(normalize_domain "${DOMAIN}")"
	[[ "${DOMAIN}" =~ ${DOMAIN_RE} ]] || die "دامنهٔ نامعتبر: '${DOMAIN}'. نمونهٔ درست: example.ir"
	[[ "${DOMAIN}" != "localhost" ]] || die "دامنهٔ localhost برای گواهی ACME معتبر نیست."
}

ask_domain() {
	local candidate
	while :; do
		ask candidate "دامنهٔ اصلی (مثال: example.ir) بدون https://"
		DOMAIN="$(normalize_domain "${candidate}")"
		if [[ "${DOMAIN}" =~ ${DOMAIN_RE} && "${DOMAIN}" != "localhost" ]]; then
			return 0
		fi
		info "  دامنهٔ نامعتبر: '${candidate}'. نمونهٔ درست: example.ir"
	done
}

valid_db_password() { [[ "$1" =~ ${DB_PASS_RE} ]]; }

if [[ "${PASSWORD_STDIN}" -eq 1 ]]; then
	IFS= read -r ADMIN_PASSWORD_FROM_STDIN || true
	[[ -n "${ADMIN_PASSWORD_FROM_STDIN}" ]] || die "stdin خالی است؛ رمز سوپرادمین خوانده نشد."
fi

if [[ "${NONINTERACTIVE}" -eq 0 ]]; then
	hr
	info "نصب تعاملی سامانه — پاسخ‌ها فقط برای ساخت .env استفاده می‌شوند."
	hr

	[[ -n "${DOMAIN}" ]] || ask_domain
	validate_domain
	[[ -n "${ACME_EMAIL}" ]] || ask_optional ACME_EMAIL "ایمیل ACME برای Let's Encrypt (خالی = بدون ایمیل)"
	if [[ -z "${TLS_ISSUER}" ]]; then
		info "نوع گواهی: 1) acme (گواهی عمومی Let's Encrypt)  2) internal (CA محلی، برای آزمایشگاه/شبکهٔ بسته)"
		local_choice=""
		ask local_choice "انتخاب" "1"
		case "${local_choice}" in
			2|internal) TLS_ISSUER="internal" ;;
			*) TLS_ISSUER="acme" ;;
		esac
	fi
	if [[ "${TLS_ISSUER}" == "acme" && "${USE_STAGING}" -eq 0 ]]; then
		staging_choice=""
		ask_optional staging_choice "CA آزمایشی (staging) استفاده شود؟ فقط برای تست (y/N)"
		if [[ "${staging_choice,,}" == "y" || "${staging_choice,,}" == "yes" ]]; then USE_STAGING=1; fi
	fi

	[[ -n "${CONF_DB_NAME}" ]] || ask CONF_DB_NAME "نام دیتابیس کنفرانس" "conference"
	[[ -n "${CONF_DB_USER}" ]] || ask CONF_DB_USER "کاربر دیتابیس کنفرانس" "conference"
	if [[ -z "${CONF_DB_PASSWORD}" ]]; then
		info "رمز دیتابیس کنفرانس (Enter = تولید تصادفی ۴۸ کاراکتری)"
		manual_db_pass=""
		if ! IFS= read -rs manual_db_pass; then die "ورودی پایان یافت؛ پرسش‌ها ناقص ماند."; fi
		printf '\n'
		if [[ -n "${manual_db_pass}" ]]; then
			valid_db_password "${manual_db_pass}" || die "رمز دیتابیس فقط می‌تواند شامل حروف، رقم و . _ ~ = + - و بین ۱۶ تا ۶۴ کاراکتر باشد."
			CONF_DB_PASSWORD="${manual_db_pass}"
		fi
	fi

	[[ -n "${ADMIN_USER}" ]] || ask ADMIN_USER "نام کاربری سوپرادمین" "admin"
	[[ -n "${ADMIN_EMAIL}" ]] || ask_optional ADMIN_EMAIL "ایمیل سوپرادمین (خالی = بدون ایمیل)"
	if [[ -z "${ADMIN_PASSWORD}" && -z "${ADMIN_PASSWORD_FROM_STDIN}" ]]; then
		ask_secret ADMIN_PASSWORD "رمز سوپرادمین" 8
	fi

	smtp_choice=""
	ask_optional smtp_choice "ارسال ایمیل واقعی با SMTP فعال شود؟ (y/N؛ خالی = ایمیل‌ها فقط در لاگ کانتینر چاپ می‌شوند)"
	if [[ "${smtp_choice,,}" == "y" || "${smtp_choice,,}" == "yes" ]]; then
		ask CONF_SMTP_HOST "آدرس سرور SMTP (مثال: smtp.gmail.com)"
		[[ "${CONF_SMTP_HOST}" != *" "* ]] || die "آدرس SMTP نباید فاصله داشته باشد."
		ask CONF_SMTP_PORT "پورت SMTP" "587"
		if ! [[ "${CONF_SMTP_PORT}" =~ ^[0-9]{2,5}$ ]] || (( CONF_SMTP_PORT < 1 || CONF_SMTP_PORT > 65535 )); then
			die "پورت SMTP نامعتبر است: ${CONF_SMTP_PORT}"
		fi
		ask_optional CONF_SMTP_USER "کاربر SMTP (خالی = بدون احراز هویت)"
		if [[ -n "${CONF_SMTP_USER}" ]]; then
			printf 'رمز SMTP: '
			if ! IFS= read -rs CONF_SMTP_PASSWORD; then die "ورودی پایان یافت؛ پرسش‌ها ناقص ماند."; fi
			printf '\n'
		fi
		ask_optional CONF_DEFAULT_FROM_EMAIL "فرستندهٔ پیش‌فرض (خالی = no-reply@<DOMAIN>)"
		if [[ -n "${CONF_DEFAULT_FROM_EMAIL}" && ! "${CONF_DEFAULT_FROM_EMAIL}" =~ ${EMAIL_RE} ]]; then
			die "ایمیل فرستنده نامعتبر است: ${CONF_DEFAULT_FROM_EMAIL}"
		fi
		ssl_choice=""
		ask_optional ssl_choice "اتصال رمزنگاری‌شدهٔ SSL/SMTPS (معمولاً پورت ۴۶۵)؟ (y/N؛ خالی = STARTTLS/TLS)"
		if [[ "${ssl_choice,,}" == "y" || "${ssl_choice,,}" == "yes" ]]; then
			CONF_SMTP_USE_SSL="1"
			CONF_SMTP_USE_TLS="0"
		fi
	fi

	hr
	info "خلاصهٔ تنظیمات:"
	if [[ "${DOMAIN}" == conference.* ]]; then
		info "  توجه: دامنه با conference. شروع می‌شود؛ سایت روی conference.${DOMAIN} قرار می‌گیرد."
	fi
	info "  دامنه:            ${DOMAIN}"
	info "  دامنهٔ کنفرانس:   conference.${DOMAIN}"
	info "  گواهی:            ${TLS_ISSUER}$([[ ${USE_STAGING} -eq 1 ]] && printf ' (staging CA)')"
	info "  دیتابیس کنفرانس:  ${CONF_DB_NAME} / کاربر ${CONF_DB_USER}"
	info "  سوپرادمین:        ${ADMIN_USER}$([[ -n "${ADMIN_EMAIL}" ]] && printf " <${ADMIN_EMAIL}>")"
	if [[ -n "${CONF_SMTP_HOST}" ]]; then
		info "  SMTP:             ${CONF_SMTP_HOST}:${CONF_SMTP_PORT}"
	else
		info "  SMTP:             تنظیم نشد (ایمیل‌ها در لاگ کانتینر)"
	fi
	info "  رمزهای دیتابیس و SECRET_KEY: تصادفی (در .env، مود ۶۰۰)"
	confirm=""
	ask_optional confirm "ادامه؟ (y/N)"
	[[ "${confirm,,}" == "y" || "${confirm,,}" == "yes" ]] || die "لغو شد؛ هیچ تغییری اعمال نشد."
else
	[[ -n "${DOMAIN}" ]] || die "در حالت --yes گزینهٔ --domain لازم است."
	[[ -n "${ADMIN_USER}" ]] || die "در حالت --yes گزینهٔ --admin-user لازم است."
	[[ "${PASSWORD_STDIN}" -eq 1 ]] || die "در حالت --yes گزینهٔ --password-stdin لازم است (رمز در argv قرار نگیرد)."
	[[ -n "${TLS_ISSUER}" ]] || TLS_ISSUER="acme"
	CONF_DB_NAME="${CONF_DB_NAME:-conference}"
	CONF_DB_USER="${CONF_DB_USER:-conference}"
fi

ADMIN_PASSWORD="${ADMIN_PASSWORD:-${ADMIN_PASSWORD_FROM_STDIN}}"

# ---------------------------------------------------------------------------
# ۳) اعتبارسنجی
# ---------------------------------------------------------------------------
validate_domain

[[ "${TLS_ISSUER}" == "acme" || "${TLS_ISSUER}" == "internal" ]] || die "نوع گواهی باید acme یا internal باشد."
if [[ -n "${ACME_EMAIL}" && ! "${ACME_EMAIL}" =~ ${EMAIL_RE} ]]; then
	die "ایمیل ACME نامعتبر است: ${ACME_EMAIL}"
fi

[[ "${CONF_DB_NAME}" =~ ${DB_IDENT_RE} ]] || die "نام دیتابیس نامعتبر است (فقط حروف انگلیسی، رقم و _ تا ۳۲ کاراکتر)."
[[ "${CONF_DB_USER}" =~ ${DB_IDENT_RE} ]] || die "کاربر دیتابیس نامعتبر است (فقط حروف انگلیسی، رقم و _ تا ۳۲ کاراکتر)."
for reserved in mysql sys performance_schema information_schema; do
	[[ "${CONF_DB_NAME,,}" != "${reserved}" ]] || die "نام دیتابیس ${reserved} رزرو شده است."
done

[[ "${ADMIN_USER}" =~ ${USERNAME_RE} ]] || die "نام کاربری سوپرادمین نامعتبر است (۳ تا ۱۵۰ کاراکتر: حروف، رقم و _ . @ + -)."
[[ -z "${ADMIN_EMAIL}" || "${ADMIN_EMAIL}" =~ ${EMAIL_RE} ]] || die "ایمیل سوپرادمین نامعتبر است: ${ADMIN_EMAIL}"
[[ ${#ADMIN_PASSWORD} -ge 8 ]] || die "رمز سوپرادمین باید حداقل ۸ کاراکتر باشد."

[[ -n "${CONF_DB_PASSWORD}" ]] || CONF_DB_PASSWORD="$(gen 24)"
valid_db_password "${CONF_DB_PASSWORD}" || die "رمز دیتابیس باید ۱۶ تا ۶۴ کاراکتر از حروف، رقم و . _ ~ = + - باشد."

DB_NAME="mysite"
DB_USER="mysite"
[[ "${CONF_DB_NAME}" != "${DB_NAME}" ]] || die "نام دیتابیس کنفرانس نباید ${DB_NAME} باشد."
[[ "${CONF_DB_USER}" != "${DB_USER}" ]] || die "کاربر دیتابیس کنفرانس نباید ${DB_USER} باشد."
DB_PASSWORD="$(gen 24)"
DB_ROOT_PASSWORD="$(gen 32)"
CONF_SECRET_KEY="$(gen 32)"
ACME_CA="https://acme-v02.api.letsencrypt.org/directory"
if [[ "${USE_STAGING}" -eq 1 ]]; then ACME_CA="https://acme-staging-v02.api.letsencrypt.org/directory"; fi

for value_name in DB_PASSWORD DB_ROOT_PASSWORD CONF_SECRET_KEY; do
	[[ "${!value_name}" =~ ^[0-9a-f]{48,64}$ ]] || die "تولید ${value_name} ناموفق بود."
done

if [[ "${SKIP_DNS}" -eq 0 && "${TLS_ISSUER}" == "acme" ]]; then
	if command -v getent >/dev/null 2>&1; then
		resolved="$(getent ahostsv4 "${DOMAIN}" 2>/dev/null | awk 'NR==1 {print $1}' || true)"
		if [[ -z "${resolved}" ]]; then
			info "هشدار: رکورد A برای ${DOMAIN} پیدا نشد. صدور گواهی تا انتشار DNS شکست می‌خورد."
		else
			public_ip="$(curl -fsS --max-time 5 https://api.ipify.org 2>/dev/null || true)"
			if [[ -n "${public_ip}" && "${public_ip}" != "${resolved}" ]]; then
				info "هشدار: ${DOMAIN} به ${resolved} اشاره می‌کند اما IP عمومی این سرور ${public_ip} است."
			fi
		fi
	fi
fi

# ---------------------------------------------------------------------------
# ۴) ساخت اتمیک .env
# ---------------------------------------------------------------------------
declare -A OVERRIDES=(
	[DOMAIN]="${DOMAIN}"
	[TLS_ISSUER]="${TLS_ISSUER}"
	[ACME_CA]="${ACME_CA}"
	[ACME_EMAIL]="${ACME_EMAIL}"
	[DB_NAME]="${DB_NAME}"
	[DB_USER]="${DB_USER}"
	[DB_PASSWORD]="${DB_PASSWORD}"
	[DB_ROOT_PASSWORD]="${DB_ROOT_PASSWORD}"
	[CONF_DB_NAME]="${CONF_DB_NAME}"
	[CONF_DB_USER]="${CONF_DB_USER}"
	[CONF_DB_PASSWORD]="${CONF_DB_PASSWORD}"
	[CONF_SECRET_KEY]="${CONF_SECRET_KEY}"
	[CONF_SMTP_HOST]="${CONF_SMTP_HOST}"
	[CONF_SMTP_PORT]="${CONF_SMTP_PORT}"
	[CONF_SMTP_USER]="${CONF_SMTP_USER}"
	[CONF_SMTP_PASSWORD]="${CONF_SMTP_PASSWORD}"
	[CONF_DEFAULT_FROM_EMAIL]="${CONF_DEFAULT_FROM_EMAIL}"
	[CONF_SMTP_USE_TLS]="${CONF_SMTP_USE_TLS}"
	[CONF_SMTP_USE_SSL]="${CONF_SMTP_USE_SSL}"
)

umask 077
TMP_ENV="$(mktemp .env.tmp.XXXXXXXX)"
while IFS= read -r line || [[ -n "${line}" ]]; do
	if [[ "${line}" != *=* || "${line}" == \#* ]]; then
		printf '%s\n' "${line}"
		continue
	fi
	key="${line%%=*}"
	if [[ -n "${OVERRIDES[${key}]+x}" ]]; then
		printf '%s=%s\n' "${key}" "${OVERRIDES[${key}]}"
		unset "OVERRIDES[${key}]"
	else
		printf '%s\n' "${line}"
	fi
done < .env.example > "${TMP_ENV}"

if [[ ${#OVERRIDES[@]} -gt 0 ]]; then
	printf '\n# ---------------------------------------------------------------------------\n' >> "${TMP_ENV}"
	printf '# Values collected by scripts/install.sh\n' >> "${TMP_ENV}"
	printf '# ---------------------------------------------------------------------------\n' >> "${TMP_ENV}"
	for key in "${!OVERRIDES[@]}"; do
		printf '%s=%s\n' "${key}" "${OVERRIDES[${key}]}" >> "${TMP_ENV}"
	done
fi

for key in "${REQUIRED_ENV_KEYS[@]}"; do
	[[ "$(grep -c "^${key}=" "${TMP_ENV}")" == "1" ]] || die "کلید ${key} در .env یکتا نیست یا وجود ندارد."
done
chmod 600 "${TMP_ENV}"
ln -T "${TMP_ENV}" .env || die "ساخت .env ناموفق بود."
rm -f "${TMP_ENV}"
TMP_ENV=""
info "OK: .env ساخته شد (مود ۶۰۰)."

unset OVERRIDES
unset DB_PASSWORD DB_ROOT_PASSWORD CONF_DB_PASSWORD CONF_SECRET_KEY CONF_SMTP_PASSWORD

# ---------------------------------------------------------------------------
# ۵) بالا آوردن سرویس‌ها
# ---------------------------------------------------------------------------
if ! docker compose config -q; then
	rm -f .env
	die ".env نامعتبر است؛ docker compose config خطا داد (.env حذف شد تا دوباره قابل ساخت باشد)."
fi

info "در حال ساخت ایمیج و بالا آوردن سرویس‌ها (چند دقیقه طول می‌کشد)..."
up_args=(up -d)
if [[ "${BUILD}" -eq 1 ]]; then up_args+=(--build); fi
if ! docker compose "${up_args[@]}"; then
	printf '\nERROR: بالا آمدن سرویس‌ها ناموفق بود. .env حفظ شد.\n' >&2
	docker compose logs --tail=60 conference caddy >&2 || true
	printf '\nبرای تلاش دوباره: docker compose %s\n' "${up_args[*]}" >&2
	exit 1
fi

wait_for_app() {
	local i
	for ((i = 0; i < 90; i++)); do
		if docker compose exec -T conference python -c \
			"import socket; socket.create_connection(('127.0.0.1', 8000), 2)" >/dev/null 2>&1; then
			return 0
		fi
		sleep 2
	done
	return 1
}

info "در انتظار آماده شدن برنامه (migrate، collectstatic و seed داده‌های مرجع)..."
if ! wait_for_app; then
	printf '\nERROR: برنامه در ۳ دقیقه پاسخ نداد. .env حفظ شد.\n' >&2
	docker compose logs --tail=80 conference >&2 || true
	exit 1
fi

# ---------------------------------------------------------------------------
# ۶) ساخت سوپرادمین
# ---------------------------------------------------------------------------
admin_args=(exec -T conference python manage.py create_admin
	--username "${ADMIN_USER}" --role superadmin)
if [[ -n "${ADMIN_EMAIL}" ]]; then admin_args+=(--email "${ADMIN_EMAIL}"); fi
admin_args+=(--password-stdin)

create_admin() {
	printf '%s\n' "${1}" | docker compose "${admin_args[@]}" 2>&1
}

attempt=1
while :; do
	if output="$(create_admin "${ADMIN_PASSWORD}")"; then
		printf '%s\n' "${output}"
		break
	fi
	printf '%s\n' "${output}" >&2
	if [[ "${attempt}" -ge 3 || "${NONINTERACTIVE}" -eq 1 ]]; then
		printf '\nERROR: ساخت سوپرادمین ناموفق بود. .env و سرویس‌ها دست‌نخورده‌اند.\n' >&2
		printf 'دستور دستی:\n  docker compose exec conference python manage.py create_admin \\\n' >&2
		printf '    --username %s --role superadmin --password-stdin\n' "${ADMIN_USER}" >&2
		exit 1
	fi
	info "رمز پذیرفته نشد؛ رمز قوی‌تری وارد کنید."
	ask_secret ADMIN_PASSWORD "رمز سوپرادمین" 8
	attempt=$((attempt + 1))
done
unset ADMIN_PASSWORD

# ---------------------------------------------------------------------------
# ۷) بررسی نهایی HTTPS و خلاصه
# ---------------------------------------------------------------------------
https_ok=0
if [[ "${SKIP_HTTPS}" -eq 0 ]]; then
	info "بررسی HTTPS روی https://conference.${DOMAIN}/ ..."
	for ((i = 0; i < 30; i++)); do
		if curl -fsS -o /dev/null --max-time 8 "https://conference.${DOMAIN}/"; then
			https_ok=1
			break
		fi
		sleep 2
	done
	[[ "${https_ok}" -eq 1 ]] || info "هشدار: HTTPS هنوز آماده نیست (DNS/ACME). لاگ: docker compose logs -f caddy"
fi

hr
info "نصب کامل شد."
info ""
info "  سایت کنفرانس:     https://conference.${DOMAIN}/"
info "  یلدای کوانتومی:   https://conference.${DOMAIN}/quantum-yalda/"
info "  ورود داوران:      https://conference.${DOMAIN}/reviewer/login/"
info "  ورود دانشجویان:   https://conference.${DOMAIN}/student/login/"
info "  ورود مدیر محتوا:  https://conference.${DOMAIN}/creator/login/"
info "  سوپرادمین:        ${ADMIN_USER}"
info ""
info "دستورهای بعدی:"
info "  docker compose ps"
info "  docker compose logs -f conference"
info "  scripts/check.sh"
info "  scripts/backup.sh"
info ""
info ".env شامل همهٔ رمزهاست (مود ۶۰۰)؛ آن را جدا از داده‌ها بکاپ بگیرید."
hr

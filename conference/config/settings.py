"""
Django settings for the conference application.

Everything deployment-specific comes from environment variables so the same
image can run on a laptop, on staging and in production.
"""
from datetime import timedelta
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=""):
    value = os.environ.get(name)
    return default if value is None else value


def env_bool(name, default=False):
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name, default=()):
    raw = os.environ.get(name, "")
    items = [item.strip() for item in raw.split(",") if item.strip()]
    return items or list(default)


# ---------------------------------------------------------------------------
# Core / deployment
# ---------------------------------------------------------------------------
DOMAIN = env("DOMAIN", "sbu-lapri.ir").strip() or "sbu-lapri.ir"
CONFERENCE_HOST = f"conference.{DOMAIN}"

DEBUG = env_bool("CONF_DEBUG", False)

SECRET_KEY = env("CONF_SECRET_KEY", "").strip()
if not SECRET_KEY:
    if DEBUG or env("DJANGO_DB_ENGINE") == "sqlite":
        SECRET_KEY = "insecure-development-only-key"
    else:
        raise RuntimeError("CONF_SECRET_KEY must be set (see .env.example).")

ALLOWED_HOSTS = env_list("CONF_ALLOWED_HOSTS", [CONFERENCE_HOST])
CSRF_TRUSTED_ORIGINS = [f"https://{CONFERENCE_HOST}"] + env_list(
    "CONF_EXTRA_CSRF_ORIGINS"
)

# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    "daphne",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "whitenoise.runserver_nostatic",
    "axes",
    "accounts",
    "audit",
    "reviews",
    "services",
    "support",
    "content",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "accounts.security.ChallengeMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Axes must stay last.
    "axes.middleware.AxesMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "config.context_processors.site",
                "accounts.security.challenge_context",
            ],
            "builtins": ["accounts.templatetags.fa"],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# ---------------------------------------------------------------------------
# Channels / realtime (live support chat)
# An empty CONF_REDIS_URL falls back to the in-memory layer (single process,
# development only). Production uses the bundled Redis service.
# ---------------------------------------------------------------------------
_redis_url = env("CONF_REDIS_URL", "").strip()
if not _redis_url and not DEBUG and env("DJANGO_DB_ENGINE", "mysql") != "sqlite":
    # Production default: the bundled compose redis service.
    _redis_url = "redis://redis:6379/0"
if _redis_url:
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {"hosts": [_redis_url]},
        }
    }
else:
    CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
ATOMIC_REQUESTS = True

if env("DJANGO_DB_ENGINE", "mysql") == "sqlite":
    # Development / test convenience only; production always uses MySQL.
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
            "ATOMIC_REQUESTS": ATOMIC_REQUESTS,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": env("CONF_DB_NAME", "conference"),
            "USER": env("CONF_DB_USER", "conference"),
            "PASSWORD": env("CONF_DB_PASSWORD", ""),
            "HOST": env("CONF_DB_HOST", "db"),
            "PORT": env("CONF_DB_PORT", "3306"),
            "CONN_MAX_AGE": int(env("CONF_DB_CONN_MAX_AGE", "60") or 60),
            "CONN_HEALTH_CHECKS": True,
            "ATOMIC_REQUESTS": ATOMIC_REQUESTS,
            "OPTIONS": {
                "charset": "utf8mb4",
                "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
            },
            "TEST": {
                "CHARSET": "utf8mb4",
                "COLLATION": "utf8mb4_unicode_ci",
            },
        }
    }

# ---------------------------------------------------------------------------
# Authentication / authorization
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"

# Production Redis counters are atomic across workers; local/test uses a
# shared SQL cache table (created by the test runner or the entrypoint).
CACHES = {
    "default": (
        {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": _redis_url}
        if _redis_url else
        {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "security_rate_cache"}
    )
}

AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 5},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]

# ---------------------------------------------------------------------------
# Security (application sits behind Caddy, which terminates TLS)
# ---------------------------------------------------------------------------
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 8 * 60 * 60  # 8 hours
SESSION_EXPIRE_AT_BROWSER_CLOSE = False

CSRF_COOKIE_SECURE = True
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = False  # the CSRF token must be readable by forms

X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"

# Conservative HSTS: one hour. Raise to 31536000 (1 year) only after you are
# sure the domain will stay HTTPS-only (see README).
SECURE_HSTS_SECONDS = int(env("CONF_HSTS_SECONDS", "3600") or 3600)
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False

# ---------------------------------------------------------------------------
# Brute-force protection (django-axes)
# ---------------------------------------------------------------------------
AXES_ENABLED = env_bool("AXES_ENABLED", True)
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=15)
# Lock on the username + client IP combination only.
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_RESET_ON_SUCCESS = True
AXES_ENABLE_ADMIN = False
AXES_CLIENT_IP_CALLABLE = "audit.utils.get_client_ip"
AXES_IPWARE_PROXY_COUNT = None
AXES_LOCKOUT_TEMPLATE = "auth/lockout.html"

# Only these peers may inject X-Forwarded-For (the app port is not published,
# so only Caddy / other containers can reach it).
TRUSTED_PROXY_CIDRS = env_list(
    "CONF_TRUSTED_PROXY_CIDRS",
    [
        "127.0.0.0/8",
        "::1/128",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "fc00::/7",
    ],
)

# ---------------------------------------------------------------------------
# i18n / timezone
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "fa"
TIME_ZONE = "Asia/Tehran"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Static files (served by WhiteNoise under a dedicated prefix)
# ---------------------------------------------------------------------------
STATIC_URL = "/_static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

# User-uploaded content (images, PDFs) managed by the creator_admin panel.
MEDIA_URL = "/media/"
_media_root = env("CONF_MEDIA_ROOT", "").strip()
MEDIA_ROOT = Path(_media_root).resolve() if _media_root else BASE_DIR / "media"

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Email (console backend when no SMTP host is configured)
# ---------------------------------------------------------------------------
SMTP_HOST = env("CONF_SMTP_HOST").strip()
EMAIL_BACKEND = env(
    "CONF_EMAIL_BACKEND",
    "django.core.mail.backends.smtp.EmailBackend"
    if SMTP_HOST
    else "django.core.mail.backends.console.EmailBackend",
)
EMAIL_HOST = SMTP_HOST or "localhost"
EMAIL_PORT = int(env("CONF_SMTP_PORT", "587") or 587)
EMAIL_HOST_USER = env("CONF_SMTP_USER")
EMAIL_HOST_PASSWORD = env("CONF_SMTP_PASSWORD")
EMAIL_USE_TLS = env_bool("CONF_SMTP_USE_TLS", True)
EMAIL_USE_SSL = env_bool("CONF_SMTP_USE_SSL", False)
EMAIL_TIMEOUT = int(env("CONF_SMTP_TIMEOUT", "20") or 20)
DEFAULT_FROM_EMAIL = env("CONF_DEFAULT_FROM_EMAIL", "").strip() or f"no-reply@{DOMAIN}"

PASSWORD_RESET_TIMEOUT = 3 * 24 * 60 * 60  # 3 days for password-setup links

# ---------------------------------------------------------------------------
# Site / conference identity
# ---------------------------------------------------------------------------
CONFERENCE_TITLE = env(
    "CONFERENCE_TITLE",
    "سی‌وسومین کنفرانس اپتیک و فوتونیک ایران و "
    "نوزدهمین کنفرانس مهندسی و فناوری فوتونیک ایران",
)
CONFERENCE_SHORT_TITLE = env("CONFERENCE_SHORT_TITLE", "کنفرانس اپتیک و فوتونیک ایران")

LOGIN_URL = "/reviewer/login/"
LOGIN_REDIRECT_URL = "/reviewer/"
LOGOUT_REDIRECT_URL = "/reviewer/login/"

# ---------------------------------------------------------------------------
# Logging (stdout only; docker collects it)
# ---------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "simple",
        }
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django.request": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
        "axes": {"handlers": ["console"], "level": "WARNING", "propagate": False},
    },
}

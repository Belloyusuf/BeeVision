"""
BeeVision — Development Settings
Local developer environment. Never use in production.
"""

from .base import *  # noqa: F401, F403

# ---------------------------------------------------------------------------
# Debug
# ---------------------------------------------------------------------------
DEBUG = True
SECRET_KEY = "django-insecure-dev-only-key-do-not-use-in-production-beevision-2026"
ALLOWED_HOSTS = ["*"]

# ---------------------------------------------------------------------------
# Local dev without GDAL: use standard postgres backend.
# Install GDAL (sudo zypper install -y libgdal37 libgdal-drivers libgeos3_12_2
# libgeos_c1 libproj25 gdal-bin) and remove these two overrides to restore
# full GeoDjango support.
# ---------------------------------------------------------------------------
DATABASES["default"]["ENGINE"] = "django.db.backends.postgresql"  # noqa: F405

# Remove django.contrib.gis until GDAL is available on this machine
INSTALLED_APPS = [app for app in INSTALLED_APPS  # noqa: F405
                  if app != "django.contrib.gis"]

# ---------------------------------------------------------------------------
# File storage — local filesystem in development (no S3/MinIO needed)
# Django 5.2: STORAGES replaces the removed DEFAULT_FILE_STORAGE setting.
# ---------------------------------------------------------------------------
STORAGES = {  # noqa: F405 — imported via star-import from base
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}
MEDIA_ROOT = BASE_DIR / "media"  # noqa: F405
MEDIA_URL = "/media/"

# ---------------------------------------------------------------------------
# Dev-only apps
# ---------------------------------------------------------------------------
INSTALLED_APPS += [  # noqa: F405
    "debug_toolbar",
]

MIDDLEWARE += [  # noqa: F405
    "debug_toolbar.middleware.DebugToolbarMiddleware",
]

INTERNAL_IPS = ["127.0.0.1"]

# ---------------------------------------------------------------------------
# Database — override if using local postgres instead of Docker
# ---------------------------------------------------------------------------
# No overrides needed; docker-compose sets DB_* env vars.

# ---------------------------------------------------------------------------
# Email — console backend in dev
# ---------------------------------------------------------------------------
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# ---------------------------------------------------------------------------
# Sessions — shorter timeout in dev to surface issues early
# ---------------------------------------------------------------------------
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False

# ---------------------------------------------------------------------------
# Password hashing — faster in dev (fewer iterations)
# ---------------------------------------------------------------------------
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

# ---------------------------------------------------------------------------
# CORS — permissive in dev for API testing tools
# ---------------------------------------------------------------------------
CORS_ALLOW_ALL_ORIGINS = True

# ---------------------------------------------------------------------------
# Logging — more verbose in dev
# ---------------------------------------------------------------------------
import logging  # noqa: E402

LOGGING["loggers"]["beevision"]["level"] = "DEBUG"  # noqa: F405
LOGGING["loggers"]["django"]["level"] = "INFO"  # noqa: F405

# ---------------------------------------------------------------------------
# django-debug-toolbar: show queries
# ---------------------------------------------------------------------------
DEBUG_TOOLBAR_CONFIG = {
    "SHOW_TOOLBAR_CALLBACK": lambda request: DEBUG,
}

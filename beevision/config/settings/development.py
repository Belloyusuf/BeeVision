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
# GeoDjango — tell Django exactly where the native libraries are.
# libgdal37, libgeos_c, libproj are installed on this machine.
# ---------------------------------------------------------------------------
GDAL_LIBRARY_PATH  = "/usr/lib64/libgdal.so.37"
GEOS_LIBRARY_PATH  = "/usr/lib64/libgeos_c.so.1"
PROJ_LIBRARY_PATH  = "/usr/lib64/libproj.so.25"

# Use the PostGIS backend (GDAL is now available, so this works)
# Remove the postgresql override that was blocking geo queries.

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
# Session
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

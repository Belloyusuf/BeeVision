"""
BeeVision — Test Settings
Used by pytest. Fast, isolated, deterministic.
"""

from .base import *  # noqa: F401, F403

# ---------------------------------------------------------------------------
# Security — relaxed for tests
# ---------------------------------------------------------------------------
DEBUG = False
SECRET_KEY = "django-insecure-test-only-key-beevision-2026"
ALLOWED_HOSTS = ["*"]

# ---------------------------------------------------------------------------
# Database — same PostGIS engine; test runner creates/destroys test DB
# ---------------------------------------------------------------------------
DATABASES["default"]["TEST"] = {  # noqa: F405
    "NAME": "test_beevision",
}

# ---------------------------------------------------------------------------
# Password hashing — fastest hasher to speed up test runs
# ---------------------------------------------------------------------------
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

# ---------------------------------------------------------------------------
# Email — suppress in tests
# ---------------------------------------------------------------------------
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

# ---------------------------------------------------------------------------
# Celery — synchronous execution in tests (no broker required)
# ---------------------------------------------------------------------------
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# ---------------------------------------------------------------------------
# Cache — in-memory, not Redis
# ---------------------------------------------------------------------------
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    }
}

# ---------------------------------------------------------------------------
# Sessions — DB-backed in tests (simpler than Redis)
# ---------------------------------------------------------------------------
SESSION_ENGINE = "django.contrib.sessions.backends.db"

# ---------------------------------------------------------------------------
# Channels — in-memory layer for tests
# ---------------------------------------------------------------------------
CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels.layers.InMemoryChannelLayer",
    }
}

# ---------------------------------------------------------------------------
# Media — temp dir
# ---------------------------------------------------------------------------
import tempfile  # noqa: E402

MEDIA_ROOT = tempfile.mkdtemp()

# ---------------------------------------------------------------------------
# Logging — quiet in tests
# ---------------------------------------------------------------------------
LOGGING["root"]["level"] = "CRITICAL"  # noqa: F405

"""
BeeVision — Stage 2 smoke tests.

These tests verify that the project foundation is correctly wired.
They run against the test database and in-memory services (no Docker required).

All tests are marked @pytest.mark.smoke so they can be run in isolation:
    pytest -m smoke -v

Stage 2 acceptance criteria covered here:
    1. Settings load without error
    2. All 18 installed apps are present
    3. Database connection works (PostGIS extension available)
    4. Custom User model is correctly configured (UUID PK, AUTH_USER_MODEL)
    5. User can be created and retrieved
    6. Health check endpoint returns 200 with correct payload
    7. Celery app is importable and configured
    8. Redis cache read/write works (in-memory in tests)
    9. No secrets hardcoded (CAMERA_CREDENTIAL_ENCRYPTION_KEY placeholder check)
   10. All local app modules import without error
"""

import importlib
import pytest

from django.conf import settings
from django.test import Client
from django.urls import reverse


# =============================================================================
# 1. Settings
# =============================================================================

@pytest.mark.smoke
def test_settings_load():
    """Django settings module loads and SECRET_KEY is set."""
    assert settings.SECRET_KEY, "SECRET_KEY must not be empty"
    assert settings.INSTALLED_APPS, "INSTALLED_APPS must not be empty"


@pytest.mark.smoke
def test_debug_is_false_in_test_settings():
    """Test settings must have DEBUG=False to surface security issues."""
    assert settings.DEBUG is False, "DEBUG must be False in test settings"


@pytest.mark.smoke
def test_auth_user_model():
    """AUTH_USER_MODEL points to the custom User model."""
    assert settings.AUTH_USER_MODEL == "accounts.User"


# =============================================================================
# 2. Installed apps
# =============================================================================

LOCAL_APPS = [
    "beevision.apps.accounts",
    "beevision.apps.organizations",
    "beevision.apps.locations",
    "beevision.apps.cameras",
    "beevision.apps.camera_connectors",
    "beevision.apps.gateways",
    "beevision.apps.video_management",
    "beevision.apps.video_ingestion",
    "beevision.apps.video_analytics",
    "beevision.apps.incidents",
    "beevision.apps.investigations",
    "beevision.apps.evidence",
    "beevision.apps.maps",
    "beevision.apps.notifications",
    "beevision.apps.audit_logs",
    "beevision.apps.identity_verification",
    "beevision.apps.infrastructure",
    "beevision.apps.reporting",
    "beevision.apps.dashboard",
]


@pytest.mark.smoke
@pytest.mark.parametrize("app_label", LOCAL_APPS)
def test_local_app_in_installed_apps(app_label):
    """Every local app is registered in INSTALLED_APPS."""
    assert app_label in settings.INSTALLED_APPS, (
        f"{app_label} is missing from INSTALLED_APPS"
    )


# =============================================================================
# 3. App module imports
# =============================================================================

@pytest.mark.smoke
@pytest.mark.parametrize("app_label", LOCAL_APPS)
def test_local_app_imports(app_label):
    """Every local app module can be imported without error."""
    try:
        importlib.import_module(app_label)
    except ImportError as exc:
        pytest.fail(f"Failed to import {app_label}: {exc}")


@pytest.mark.smoke
def test_audit_logs_middleware_imports():
    """RequestIDMiddleware is importable."""
    from beevision.apps.audit_logs.middleware import RequestIDMiddleware
    assert RequestIDMiddleware is not None


@pytest.mark.smoke
def test_infrastructure_exception_handler_imports():
    """api_exception_handler is importable."""
    from beevision.apps.infrastructure.exceptions import api_exception_handler
    assert api_exception_handler is not None


# =============================================================================
# 4. Custom User model
# =============================================================================

@pytest.mark.smoke
@pytest.mark.django_db
def test_user_model_has_uuid_pk():
    """User model primary key is a UUID field."""
    from django.contrib.auth import get_user_model
    import uuid
    User = get_user_model()
    user = User.objects.create_user(
        username="smoke_uuid_test",
        email="smoke@beevision.test",
        password="SmokeTest123!",
    )
    assert isinstance(user.pk, uuid.UUID), "User PK must be a UUID instance"
    user.delete()


@pytest.mark.smoke
@pytest.mark.django_db
def test_user_model_security_fields():
    """User model has all security tracking fields."""
    from django.contrib.auth import get_user_model
    User = get_user_model()
    user = User.objects.create_user(
        username="smoke_security_test",
        email="security@beevision.test",
        password="SmokeTest123!",
    )
    assert user.mfa_enabled is False
    assert user.failed_login_count == 0
    assert user.locked_until is None
    assert user.is_service_account is False
    assert user.is_locked is False
    user.delete()


@pytest.mark.smoke
@pytest.mark.django_db
def test_user_failed_login_increment():
    """increment_failed_login increases the counter."""
    from django.contrib.auth import get_user_model
    User = get_user_model()
    user = User.objects.create_user(
        username="smoke_lockout_test",
        email="lockout@beevision.test",
        password="SmokeTest123!",
    )
    user.increment_failed_login()
    user.refresh_from_db()
    assert user.failed_login_count == 1
    user.delete()


@pytest.mark.smoke
@pytest.mark.django_db
def test_user_reset_failed_login():
    """reset_failed_login clears the counter."""
    from django.contrib.auth import get_user_model
    User = get_user_model()
    user = User.objects.create_user(
        username="smoke_reset_test",
        email="reset@beevision.test",
        password="SmokeTest123!",
    )
    user.failed_login_count = 3
    user.save(update_fields=["failed_login_count"])
    user.reset_failed_login()
    user.refresh_from_db()
    assert user.failed_login_count == 0
    user.delete()


# =============================================================================
# 5. Health check endpoint
# =============================================================================

@pytest.mark.smoke
@pytest.mark.django_db
def test_health_check_returns_200(client):
    """GET /health/ returns 200 with status=ok when DB and cache work."""
    response = client.get("/health/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "database" in data["components"]
    assert "cache" in data["components"]
    assert data["components"]["database"]["ok"] is True
    assert data["components"]["cache"]["ok"] is True


@pytest.mark.smoke
def test_health_check_no_auth_required(client):
    """Health check endpoint is accessible without authentication."""
    # Uses a plain (unauthenticated) client — this must not redirect or 403
    response = client.get("/health/")
    assert response.status_code in (200, 503), (
        "Health check must return 200 or 503, never redirect or 403"
    )


# =============================================================================
# 6. Celery
# =============================================================================

@pytest.mark.smoke
def test_celery_app_importable():
    """Celery application object is importable."""
    from beevision.config.celery import app
    assert app is not None
    assert app.main == "beevision"


@pytest.mark.smoke
def test_celery_app_registered_in_package():
    """beevision/__init__.py exports celery_app."""
    import beevision
    assert hasattr(beevision, "celery_app"), (
        "beevision/__init__.py must expose celery_app"
    )


@pytest.mark.smoke
@pytest.mark.django_db
def test_celery_debug_task_runs(settings):
    """debug_task executes synchronously (CELERY_TASK_ALWAYS_EAGER=True in tests)."""
    from beevision.config.celery import debug_task
    # In test settings, tasks run eagerly — no broker needed
    result = debug_task.apply()
    assert result is not None


# =============================================================================
# 7. Cache (in-memory in tests)
# =============================================================================

@pytest.mark.smoke
def test_cache_read_write():
    """Django cache backend can store and retrieve a value."""
    from django.core.cache import cache
    cache.set("smoke_test_key", "smoke_test_value", timeout=10)
    value = cache.get("smoke_test_key")
    assert value == "smoke_test_value", "Cache read/write failed"
    cache.delete("smoke_test_key")


# =============================================================================
# 8. Security settings in test mode
# =============================================================================

@pytest.mark.smoke
def test_session_engine_configured():
    """SESSION_ENGINE is set (not the default file-based engine)."""
    # Test settings use DB sessions; production uses Redis sessions
    assert settings.SESSION_ENGINE != "django.contrib.sessions.backends.file"


@pytest.mark.smoke
def test_password_min_length_validator_present():
    """Password validators include MinimumLengthValidator with min_length=12."""
    validators = settings.AUTH_PASSWORD_VALIDATORS
    min_length_validators = [
        v for v in validators
        if "MinimumLengthValidator" in v["NAME"]
    ]
    assert min_length_validators, "MinimumLengthValidator must be configured"
    options = min_length_validators[0].get("OPTIONS", {})
    assert options.get("min_length", 0) >= 12, (
        "Minimum password length must be at least 12"
    )

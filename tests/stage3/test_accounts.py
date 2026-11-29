"""
Stage 3 — accounts tests.

Covers: User model, login service, lockout, session timeout,
MFA service, password change, permission helpers.
"""

import uuid
from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

User = get_user_model()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_user(db, username="testop", password="StrongPass123!", **kwargs):
    return User.objects.create_user(
        username=username,
        email=f"{username}@beevision.test",
        password=password,
        **kwargs,
    )


# ---------------------------------------------------------------------------
# User model
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_user_pk_is_uuid():
    u = make_user(None, username="uuid_check")
    assert isinstance(u.pk, uuid.UUID)


@pytest.mark.django_db
def test_user_is_locked_false_when_no_lockout():
    u = make_user(None, username="notlocked")
    assert u.is_locked is False


@pytest.mark.django_db
def test_user_is_locked_true_when_locked_until_future():
    u = make_user(None, username="lockeduser")
    u.locked_until = timezone.now() + timedelta(minutes=15)
    u.save()
    assert u.is_locked is True


@pytest.mark.django_db
def test_user_is_locked_false_after_lockout_expires():
    u = make_user(None, username="expiredlock")
    u.locked_until = timezone.now() - timedelta(seconds=1)
    u.save()
    assert u.is_locked is False


@pytest.mark.django_db
def test_increment_failed_login():
    u = make_user(None, username="failcount")
    u.increment_failed_login()
    u.refresh_from_db()
    assert u.failed_login_count == 1


@pytest.mark.django_db
def test_reset_failed_login():
    u = make_user(None, username="resetcount")
    u.failed_login_count = 4
    u.save()
    u.reset_failed_login()
    u.refresh_from_db()
    assert u.failed_login_count == 0
    assert u.locked_until is None


@pytest.mark.django_db
def test_get_roles_empty_by_default():
    u = make_user(None, username="noroles")
    assert u.get_roles() == []


@pytest.mark.django_db
def test_has_beevision_permission_superuser_always_true():
    u = User.objects.create_superuser(
        username="su", email="su@beevision.test", password="SuPass123!"
    )
    assert u.has_beevision_permission("view_camera") is True
    assert u.has_beevision_permission("nonexistent_permission") is True


# ---------------------------------------------------------------------------
# Account lockout via service
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_lockout_triggered_after_max_attempts():
    from django.conf import settings
    from beevision.apps.accounts.services import _record_failed_attempt

    u = make_user(None, username="locktest")
    max_attempts = settings.BEEVISION_MAX_LOGIN_ATTEMPTS

    for _ in range(max_attempts):
        _record_failed_attempt(u)

    u.refresh_from_db()
    assert u.is_locked is True
    assert u.locked_until is not None


@pytest.mark.django_db
def test_attempt_login_returns_locked_for_locked_account(rf):
    from beevision.apps.accounts.services import attempt_login

    u = make_user(None, username="lockedlogin")
    u.locked_until = timezone.now() + timedelta(minutes=15)
    u.save()

    request = rf.post("/accounts/login/")
    request.session = {}
    request.META["REMOTE_ADDR"] = "127.0.0.1"

    user, error = attempt_login(request, "lockedlogin", "StrongPass123!")
    assert user is None
    assert error == "locked"


@pytest.mark.django_db
def test_attempt_login_returns_invalid_for_wrong_password(rf):
    from beevision.apps.accounts.services import attempt_login

    make_user(None, username="wrongpass")
    request = rf.post("/accounts/login/")
    request.session = {}
    request.META["REMOTE_ADDR"] = "127.0.0.1"

    user, error = attempt_login(request, "wrongpass", "WrongPassword!")
    assert user is None
    assert error == "invalid"


# ---------------------------------------------------------------------------
# Permission helpers
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_has_permission_unauthenticated_returns_false():
    from beevision.apps.accounts.permissions import has_permission
    from django.contrib.auth.models import AnonymousUser
    assert has_permission(AnonymousUser(), "view_camera") is False


@pytest.mark.django_db
def test_has_permission_superuser_always_true():
    from beevision.apps.accounts.permissions import has_permission
    u = User.objects.create_superuser("supertest", "s@t.test", "Pass123!")
    assert has_permission(u, "view_camera") is True
    assert has_permission(u, "made_up_permission") is True


@pytest.mark.django_db
def test_has_role_false_for_unassigned_user():
    from beevision.apps.accounts.permissions import has_role
    u = make_user(None, username="norole2")
    assert has_role(u, "System Administrator") is False


@pytest.mark.django_db
def test_has_role_true_after_group_assignment():
    from beevision.apps.accounts.permissions import has_role
    from django.contrib.auth.models import Group

    group, _ = Group.objects.get_or_create(name="Control Room Operator")
    u = make_user(None, username="withgroup")
    u.groups.add(group)
    assert has_role(u, "Control Room Operator") is True
    assert has_role(u, "Auditor") is False


# ---------------------------------------------------------------------------
# Session timeout middleware
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_session_timeout_does_not_trigger_on_fresh_session(rf, settings):
    from beevision.apps.accounts.middleware import SessionTimeoutMiddleware

    u = make_user(None, username="freshsession")
    request = rf.get("/")
    request.user = u
    request.path = "/"

    # Fresh session — no last_activity set yet
    request.session = {}
    get_response = MagicMock(return_value=MagicMock(status_code=200))
    middleware = SessionTimeoutMiddleware(get_response)
    response = middleware(request)

    assert response.status_code == 200
    assert "_session_last_activity" in request.session


@pytest.mark.django_db
def test_session_timeout_triggers_after_inactivity(rf, settings):
    from beevision.apps.accounts.middleware import SessionTimeoutMiddleware

    settings.BEEVISION_SESSION_INACTIVITY_TIMEOUT = 10  # 10 seconds

    u = make_user(None, username="timeoutsession")
    request = rf.get("/cameras/")
    request.user = u
    request.path = "/cameras/"

    # Fake last_activity 60 seconds ago
    stale_time = (timezone.now() - timedelta(seconds=60)).timestamp()
    request.session = {"_session_last_activity": stale_time}

    get_response = MagicMock(return_value=MagicMock(status_code=200))
    middleware = SessionTimeoutMiddleware(get_response)
    response = middleware(request)

    # Should redirect to login
    assert response.status_code == 302


# ---------------------------------------------------------------------------
# MFA service
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_begin_mfa_setup_creates_unconfirmed_device():
    from beevision.apps.accounts.mfa_service import begin_mfa_setup
    from django_otp.plugins.otp_totp.models import TOTPDevice

    u = make_user(None, username="mfasetup")
    device = begin_mfa_setup(u)

    assert device.user == u
    assert device.confirmed is False
    assert TOTPDevice.objects.filter(user=u, confirmed=False).count() == 1


@pytest.mark.django_db
def test_begin_mfa_setup_idempotent():
    from beevision.apps.accounts.mfa_service import begin_mfa_setup
    from django_otp.plugins.otp_totp.models import TOTPDevice

    u = make_user(None, username="mfaidem")
    begin_mfa_setup(u)
    begin_mfa_setup(u)  # call twice

    assert TOTPDevice.objects.filter(user=u, confirmed=False).count() == 1


@pytest.mark.django_db
def test_disable_mfa_requires_correct_password():
    from beevision.apps.accounts.mfa_service import disable_mfa

    u = make_user(None, username="mfadisable")
    u.mfa_enabled = True
    u.save()

    success, error = disable_mfa(u, "WrongPassword!")
    assert success is False
    assert "Incorrect password" in error


@pytest.mark.django_db
def test_disable_mfa_succeeds_with_correct_password():
    from beevision.apps.accounts.mfa_service import disable_mfa

    u = make_user(None, username="mfadisable2")
    u.mfa_enabled = True
    u.save()

    success, error = disable_mfa(u, "StrongPass123!")
    assert success is True
    u.refresh_from_db()
    assert u.mfa_enabled is False

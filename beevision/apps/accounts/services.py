"""
BeeVision — Accounts service layer.

All authentication business logic lives here, not in views.
Views call services; services call models; models never call views.
"""

import logging
from datetime import timedelta
from typing import Optional

from django.conf import settings
from django.contrib.auth import get_user_model, login as django_login, logout as django_logout
from django.utils import timezone

logger = logging.getLogger("beevision.accounts")

User = get_user_model()


# ---------------------------------------------------------------------------
# Login / lockout service
# ---------------------------------------------------------------------------

def attempt_login(request, username: str, password: str) -> tuple:
    """
    Attempt to authenticate and log in a user.

    Returns (user, error_code) where:
      - (user, None)       — success
      - (None, 'locked')   — account is locked
      - (None, 'invalid')  — wrong credentials
      - (None, 'inactive') — account inactive

    Callers must NOT perform Django's authenticate() separately; this
    function is the single entry point for all login attempts.
    """
    from django.contrib.auth import authenticate

    # Look up user first to check lockout before hitting the password hasher
    try:
        user_obj = User.objects.get(username=username)
    except User.DoesNotExist:
        # Burn the same time as a password check to prevent username enumeration
        User().set_password(password)
        _record_failed_attempt_by_username(username)
        return None, "invalid"

    if user_obj.is_locked:
        logger.warning(
            "Login attempt on locked account",
            extra={"username": username, "locked_until": str(user_obj.locked_until)},
        )
        from beevision.apps.audit_logs.services import audit_login_failure
        audit_login_failure(request, username)
        return None, "locked"

    authenticated = authenticate(request, username=username, password=password)

    if authenticated is None:
        _record_failed_attempt(user_obj)
        logger.warning("Failed login attempt", extra={"username": username})
        from beevision.apps.audit_logs.services import audit_login_failure
        audit_login_failure(request, username)
        return None, "invalid"

    if not authenticated.is_active:
        logger.warning("Login attempt on inactive account", extra={"username": username})
        return None, "inactive"

    # Success — reset failure counter and establish session
    authenticated.reset_failed_login()
    authenticated.last_login_ip = _get_client_ip(request)
    authenticated.save(update_fields=["last_login_ip", "updated_at"])

    django_login(request, authenticated)

    # Write audit record
    from beevision.apps.audit_logs.services import audit_login_success
    audit_login_success(request, authenticated)

    logger.info("Successful login", extra={"username": username, "user_id": str(authenticated.pk)})
    return authenticated, None


def logout_user(request) -> None:
    """Log out the current user and flush the session."""
    user = request.user
    django_logout(request)
    if user.is_authenticated:
        logger.info("User logged out", extra={"username": user.username})


def _record_failed_attempt(user: User) -> None:
    """Increment failure counter and lock the account if threshold is reached."""
    user.increment_failed_login()
    max_attempts = getattr(settings, "BEEVISION_MAX_LOGIN_ATTEMPTS", 5)
    if user.failed_login_count >= max_attempts:
        lockout_seconds = getattr(settings, "BEEVISION_LOCKOUT_DURATION", 900)
        user.locked_until = timezone.now() + timedelta(seconds=lockout_seconds)
        user.save(update_fields=["locked_until", "updated_at"])
        logger.warning(
            "Account locked after failed attempts",
            extra={"username": user.username, "locked_until": str(user.locked_until)},
        )


def _record_failed_attempt_by_username(username: str) -> None:
    """
    Log a failed attempt for a non-existent username.
    No lockout (no account to lock), but log for audit / rate-limit purposes.
    """
    logger.warning("Login attempt for unknown username", extra={"username": username})


def _get_client_ip(request) -> Optional[str]:
    """Extract the real client IP, respecting the X-Forwarded-For header from Nginx."""
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


# ---------------------------------------------------------------------------
# Password change service
# ---------------------------------------------------------------------------

def change_password(user: User, current_password: str, new_password: str) -> tuple:
    """
    Change a user's password after verifying the current one.

    Returns (True, None) on success or (False, error_message) on failure.
    Django's password validators are run against the new password.
    """
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError

    if not user.check_password(current_password):
        return False, "Current password is incorrect."

    try:
        validate_password(new_password, user)
    except ValidationError as e:
        return False, " ".join(e.messages)

    user.set_password(new_password)
    user.password_changed_at = timezone.now()
    user.save(update_fields=["password", "password_changed_at", "updated_at"])

    logger.info("Password changed", extra={"user_id": str(user.pk)})
    return True, None


# ---------------------------------------------------------------------------
# Session security service
# ---------------------------------------------------------------------------

def enforce_session_timeout(request) -> bool:
    """
    Check whether the current session has exceeded the inactivity timeout.
    Returns True if the session was invalidated (caller should redirect to login).
    Called from middleware or a mixin on each request.
    """
    if not request.user.is_authenticated:
        return False

    timeout = getattr(settings, "BEEVISION_SESSION_INACTIVITY_TIMEOUT", 1800)
    last_activity_key = "_session_last_activity"
    now = timezone.now().timestamp()

    last_activity = request.session.get(last_activity_key)
    if last_activity and (now - last_activity) > timeout:
        logger.info(
            "Session expired due to inactivity",
            extra={"user_id": str(request.user.pk)},
        )
        django_logout(request)
        return True

    request.session[last_activity_key] = now
    return False

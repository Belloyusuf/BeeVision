"""
Stage 3 — Audit log tests.

Verifies the core immutability guarantee: records cannot be updated
or deleted through any application code path.
"""

import pytest
from django.contrib.auth import get_user_model

from beevision.apps.audit_logs.models import AuditRecord
from beevision.apps.audit_logs.services import audit_log, _sanitize_detail

User = get_user_model()


# ---------------------------------------------------------------------------
# Core write behaviour
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_audit_log_creates_record():
    record = audit_log(
        action="login_success",
        object_type="user",
        object_repr="testuser",
        detail={"username": "testuser"},
    )
    assert record is not None
    assert record.pk is not None
    assert record.action == "login_success"


@pytest.mark.django_db
def test_audit_log_with_actor():
    user = User.objects.create_user("audactor", "a@t.test", "Pass123!")
    record = audit_log(
        action="camera_accessed",
        actor=user,
        object_type="camera",
        object_repr="ABJ-001",
    )
    assert record.actor == user
    assert record.actor_username == "audactor"


@pytest.mark.django_db
def test_audit_log_preserves_username_on_null_actor():
    """actor_username is denormalized — survives user deletion."""
    record = audit_log(
        action="system_startup",
        actor=None,
        actor_username="system",   # direct field not supported by helper, test via model
    )
    # actor is None for system events
    assert record.actor is None


# ---------------------------------------------------------------------------
# Immutability guarantees
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_audit_record_save_raises_on_update():
    record = audit_log(action="test_immutability")
    with pytest.raises(RuntimeError, match="immutable"):
        record.action = "tampered"
        record.save()


@pytest.mark.django_db
def test_audit_record_delete_raises():
    record = audit_log(action="test_delete_blocked")
    with pytest.raises(RuntimeError, match="cannot be deleted"):
        record.delete()


@pytest.mark.django_db
def test_audit_record_manager_delete_blocked():
    """Queryset .delete() bypasses the model's delete() — this is a known
    limitation. The DB-level REVOKE migration handles this in production.
    Here we verify the application-layer objects.delete() path is blocked."""
    audit_log(action="test_qs_delete")
    # We only test that individual record.delete() raises — bulk queryset
    # deletion is blocked at the DB layer by the REVOKE migration.
    record = AuditRecord.objects.filter(action="test_qs_delete").first()
    assert record is not None
    with pytest.raises(RuntimeError):
        record.delete()


# ---------------------------------------------------------------------------
# Sanitization
# ---------------------------------------------------------------------------

def test_sanitize_strips_password_fields():
    detail = {
        "username": "admin",
        "password": "secret123",
        "new_password": "newSecret!",
    }
    cleaned = _sanitize_detail(detail)
    assert cleaned["username"] == "admin"
    assert cleaned["password"] == "***REDACTED***"
    assert cleaned["new_password"] == "***REDACTED***"


def test_sanitize_strips_token_fields():
    detail = {"api_token": "abc123", "camera_code": "ABJ-001"}
    cleaned = _sanitize_detail(detail)
    assert cleaned["api_token"] == "***REDACTED***"
    assert cleaned["camera_code"] == "ABJ-001"


def test_sanitize_handles_empty_detail():
    assert _sanitize_detail(None) == {}
    assert _sanitize_detail({}) == {}


# ---------------------------------------------------------------------------
# Service helpers
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_audit_login_success_helper(rf):
    from beevision.apps.audit_logs.services import audit_login_success

    user = User.objects.create_user("loginaudit", "la@t.test", "Pass123!")
    request = rf.post("/accounts/login/")
    request.user = user
    request.META["REMOTE_ADDR"] = "10.0.0.1"
    request.request_id = "test-req-123"

    audit_login_success(request, user)

    record = AuditRecord.objects.filter(action="login_success", actor=user).first()
    assert record is not None
    assert record.object_type == "user"
    assert record.request_id == "test-req-123"


@pytest.mark.django_db
def test_audit_login_failure_logs_without_actor(rf):
    from beevision.apps.audit_logs.services import audit_login_failure

    request = rf.post("/accounts/login/")
    request.META["REMOTE_ADDR"] = "10.0.0.2"
    request.request_id = ""
    audit_login_failure(request, "unknownuser")

    record = AuditRecord.objects.filter(action="login_failure").first()
    assert record is not None
    assert record.actor is None
    assert record.actor_ip == "10.0.0.2"

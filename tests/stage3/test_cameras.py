"""
Stage 3 — Camera model, state machine, credentials tests.

These tests enforce the core governance rule:
technical reachability is NEVER the same as legal authorization.
"""

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from beevision.apps.cameras.models import Camera, CameraCredential, CameraStatus
from beevision.apps.cameras.services import (
    transition_camera_status, approve_authorization, submit_authorization_request,
    disable_camera, record_health_check,
)
from beevision.apps.organizations.models import Organization, OrgType

User = get_user_model()


def make_test_camera(db, code="TEST-001", status=CameraStatus.REGISTERED):
    org = Organization.objects.create(
        name="Camera Test Org", code="CAMORG", org_type=OrgType.UNIT
    )
    return Camera.objects.create(
        code=code, name="Test Camera", organization=org, status=status
    )


def make_superuser(db):
    return User.objects.create_superuser("camsu", "camsu@t.test", "Pass123!")


# ---------------------------------------------------------------------------
# State machine
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_new_camera_starts_registered():
    cam = make_test_camera(None)
    assert cam.status == CameraStatus.REGISTERED


@pytest.mark.django_db
def test_registered_to_discovered_is_valid():
    cam = make_test_camera(None)
    transition_camera_status(cam, CameraStatus.DISCOVERED)
    assert cam.status == CameraStatus.DISCOVERED


@pytest.mark.django_db
def test_registered_directly_to_connected_is_invalid():
    """Core rule: cannot connect a camera that was never authorized."""
    cam = make_test_camera(None)
    with pytest.raises(ValueError, match="Invalid camera status transition"):
        transition_camera_status(cam, CameraStatus.CONNECTED)


@pytest.mark.django_db
def test_discovered_to_connected_is_invalid():
    """Reachability is not authorization."""
    cam = make_test_camera(None, status=CameraStatus.DISCOVERED)
    with pytest.raises(ValueError):
        transition_camera_status(cam, CameraStatus.CONNECTED)


@pytest.mark.django_db
def test_authorization_workflow_happy_path():
    cam = make_test_camera(None)
    su = make_superuser(None)

    submit_authorization_request(cam, su, reference="AUTH-2026-001")
    assert cam.status == CameraStatus.AUTHORIZATION_PENDING

    approve_authorization(cam, su)
    assert cam.status == CameraStatus.AUTHORIZED
    assert cam.authorized_at is not None
    assert cam.authorized_by == su
    assert cam.authorization_reference == "AUTH-2026-001"


@pytest.mark.django_db
def test_unauthorized_user_cannot_authorize():
    from beevision.apps.cameras.services import approve_authorization

    cam = make_test_camera(None, status=CameraStatus.AUTHORIZATION_PENDING)
    plain_user = User.objects.create_user("plainauth", "pa@t.test", "Pass123!")

    with pytest.raises(PermissionError):
        approve_authorization(cam, plain_user)


@pytest.mark.django_db
def test_authorized_to_connected_to_offline_roundtrip():
    cam = make_test_camera(None, status=CameraStatus.AUTHORIZED)
    su = make_superuser(None)

    transition_camera_status(cam, CameraStatus.CONNECTED)
    assert cam.last_successful_connection is not None

    transition_camera_status(cam, CameraStatus.OFFLINE)
    transition_camera_status(cam, CameraStatus.CONNECTED)
    assert cam.status == CameraStatus.CONNECTED


@pytest.mark.django_db
def test_disabled_camera_cannot_connect():
    cam = make_test_camera(None, status=CameraStatus.DISABLED)
    with pytest.raises(ValueError):
        transition_camera_status(cam, CameraStatus.CONNECTED)


# ---------------------------------------------------------------------------
# Accessibility rules
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_is_accessible_only_authorized_or_connected():
    cam = make_test_camera(None, status=CameraStatus.REGISTERED)
    assert cam.is_accessible is False

    cam.status = CameraStatus.AUTHORIZED
    assert cam.is_accessible is True

    cam.status = CameraStatus.CONNECTED
    assert cam.is_accessible is True

    cam.status = CameraStatus.OFFLINE
    assert cam.is_accessible is False


@pytest.mark.django_db
def test_can_be_authorized_from_early_states():
    for status in (CameraStatus.REGISTERED, CameraStatus.DISCOVERED,
                   CameraStatus.AUTHORIZATION_PENDING):
        cam = make_test_camera(None, code=f"AUTH-{status}", status=status)
        assert cam.can_be_authorized is True

    cam = make_test_camera(None, code="AUTH-NO", status=CameraStatus.CONNECTED)
    assert cam.can_be_authorized is False


# ---------------------------------------------------------------------------
# Credential encryption
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_camera_credential_roundtrip(settings):
    from cryptography.fernet import Fernet

    settings.CAMERA_CREDENTIAL_ENCRYPTION_KEY = Fernet.generate_key().decode()
    cam = make_test_camera(None, code="CRED-001")
    su = make_superuser(None)

    from beevision.apps.cameras.services import set_camera_credentials, get_camera_credentials
    set_camera_credentials(
        cam, su, username="admin", password="CameraSecret123!",
        rtsp_url="rtsp://192.168.1.100:554/stream1",
    )

    cred = get_camera_credentials(cam, su)
    assert cred.username == "admin"
    assert cred.get_password() == "CameraSecret123!"

    # Encrypted bytes must differ from plaintext
    assert bytes(cred.password_encrypted) != b"CameraSecret123!"


@pytest.mark.django_db
def test_credential_requires_permission():
    cam = make_test_camera(None, code="CRED-002")
    su = make_superuser(None)

    from beevision.apps.cameras.services import set_camera_credentials, get_camera_credentials
    set_camera_credentials(
        cam, su, username="admin", password="Secret456!",
    )

    plain = User.objects.create_user("nocred", "nc@t.test", "Pass123!")
    with pytest.raises(PermissionError):
        get_camera_credentials(cam, plain)


@pytest.mark.django_db
def test_set_credentials_requires_permission():
    cam = make_test_camera(None, code="CRED-003")
    plain = User.objects.create_user("noset", "ns@t.test", "Pass123!")

    from beevision.apps.cameras.services import set_camera_credentials
    with pytest.raises(PermissionError):
        set_camera_credentials(cam, plain, "admin", "Denied789!")


# ---------------------------------------------------------------------------
# Health check drives state machine
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_health_check_failure_transitions_to_offline():
    cam = make_test_camera(None, status=CameraStatus.CONNECTED)

    check = record_health_check(
        camera=cam, is_reachable=False, status="offline",
        detail={"reason": "Connection refused"},
    )
    assert check.is_reachable is False
    cam.refresh_from_db()
    assert cam.status == CameraStatus.OFFLINE


@pytest.mark.django_db
def test_health_check_recovery_transitions_to_connected():
    cam = make_test_camera(None, status=CameraStatus.OFFLINE)

    record_health_check(
        camera=cam, is_reachable=True, status="ok",
        stream_resolution="1920x1080", fps=25,
    )
    cam.refresh_from_db()
    assert cam.status == CameraStatus.CONNECTED

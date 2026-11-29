"""
Stage 4 — Stream session lifecycle and authorization tests.
"""

import uuid
import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

from beevision.apps.cameras.models import Camera, CameraStatus, CameraProtocol
from beevision.apps.organizations.models import Organization, OrgType
from beevision.apps.video_ingestion.models import StreamSession, StreamSessionState

User = get_user_model()


def setup_accessible_camera(code="STRM-001"):
    org = Organization.objects.create(name="SS Org", code=f"SSORG-{code}", org_type=OrgType.NATIONAL)
    cam = Camera.objects.create(
        code=code, name="Stream Test Camera",
        organization=org, status=CameraStatus.AUTHORIZED,
        primary_protocol=CameraProtocol.MOCK,
    )
    return org, cam


def make_operator(org, role_name="Control Room Operator"):
    group, _ = Group.objects.get_or_create(name=role_name)
    user = User.objects.create_user(
        username=f"op_{uuid.uuid4().hex[:8]}",
        email="op@t.test", password="Pass123!",
    )
    user.groups.add(group)
    user.organization = org
    user.save()
    return user


# ---------------------------------------------------------------------------
# StreamSession model
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_stream_session_starts_in_starting_state():
    org, cam = setup_accessible_camera("SS-MDL-001")
    user = make_operator(org)
    session = StreamSession.objects.create(camera=cam, requested_by=user)
    assert session.state == StreamSessionState.STARTING


@pytest.mark.django_db
def test_stream_session_mark_active():
    org, cam = setup_accessible_camera("SS-MDL-002")
    user = make_operator(org)
    session = StreamSession.objects.create(camera=cam, requested_by=user)
    session.mark_active("http://example.com/index.m3u8", "vs-session-123")
    assert session.state == StreamSessionState.ACTIVE
    assert session.stream_url == "http://example.com/index.m3u8"
    assert session.video_service_session_id == "vs-session-123"


@pytest.mark.django_db
def test_stream_session_mark_failed():
    org, cam = setup_accessible_camera("SS-MDL-003")
    user = make_operator(org)
    session = StreamSession.objects.create(camera=cam, requested_by=user)
    session.mark_failed("Video service unreachable")
    assert session.state == StreamSessionState.FAILED
    assert "unreachable" in session.failure_reason


@pytest.mark.django_db
def test_stream_session_mark_ended():
    org, cam = setup_accessible_camera("SS-MDL-004")
    user = make_operator(org)
    session = StreamSession.objects.create(camera=cam, requested_by=user)
    session.mark_active("http://example.com/index.m3u8", "sess-456")
    session.mark_ended()
    assert session.state == StreamSessionState.ENDED
    assert session.ended_at is not None


# ---------------------------------------------------------------------------
# request_stream authorization checks
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_request_stream_requires_view_stream_permission(rf):
    from beevision.apps.video_ingestion.services import request_stream

    org, cam = setup_accessible_camera("SS-AUTH-001")
    user = User.objects.create_user("nostream", "ns@t.test", "Pass123!")
    user.organization = org
    user.save()

    request = rf.get(f"/cameras/{cam.code}/live/")
    request.user = user

    session, error = request_stream(request, cam)
    assert session is None
    assert "permission" in error.lower()


@pytest.mark.django_db
def test_request_stream_blocked_for_unauthorized_camera(rf):
    from beevision.apps.video_ingestion.services import request_stream

    org, cam = setup_accessible_camera("SS-AUTH-002")
    cam.status = CameraStatus.REGISTERED  # Not yet authorized
    cam.save()

    user = make_operator(org)
    request = rf.get(f"/cameras/{cam.code}/live/")
    request.user = user
    request.META["REMOTE_ADDR"] = "127.0.0.1"
    request.session = {}

    session, error = request_stream(request, cam)
    assert session is None
    assert "accessible" in error.lower() or "status" in error.lower()


@pytest.mark.django_db
def test_request_stream_blocked_outside_org_scope(rf):
    from beevision.apps.video_ingestion.services import request_stream

    org_a, cam = setup_accessible_camera("SS-AUTH-003")
    org_b = Organization.objects.create(name="Org B", code="ORGB", org_type=OrgType.REGIONAL)

    user = make_operator(org_b)  # user belongs to org_b, not org_a
    request = rf.get(f"/cameras/{cam.code}/live/")
    request.user = user
    request.META["REMOTE_ADDR"] = "127.0.0.1"
    request.session = {}

    session, error = request_stream(request, cam)
    assert session is None
    # Should be denied (access to this camera) or missing credentials
    assert error is not None


# ---------------------------------------------------------------------------
# Video management models
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_camera_layout_max_cameras():
    from beevision.apps.video_management.models import CameraLayout

    org, _ = setup_accessible_camera("LAYOUT-001")
    user = User.objects.create_user("lytuser", "ly@t.test", "Pass123!")
    user.organization = org
    user.save()

    layout = CameraLayout.objects.create(
        user=user, name="Test", grid="2x2", cameras=["", "", "", ""]
    )
    assert layout.max_cameras == 4


@pytest.mark.django_db
def test_camera_layout_set_as_default():
    from beevision.apps.video_management.models import CameraLayout

    org, _ = setup_accessible_camera("LAYOUT-002")
    user = User.objects.create_user("lytuser2", "ly2@t.test", "Pass123!")

    layout1 = CameraLayout.objects.create(user=user, name="L1", grid="2x2", is_default=True)
    layout2 = CameraLayout.objects.create(user=user, name="L2", grid="3x3", is_default=False)

    layout2.set_as_default()
    layout1.refresh_from_db()

    assert layout2.is_default is True
    assert layout1.is_default is False


@pytest.mark.django_db
def test_recording_duration():
    from beevision.apps.video_management.models import Recording
    from django.utils import timezone
    from datetime import timedelta

    org, cam = setup_accessible_camera("REC-001")
    start = timezone.now()
    end   = start + timedelta(minutes=30, seconds=15)

    rec = Recording.objects.create(
        camera=cam,
        started_at=start,
        ended_at=end,
        storage_key="bucket/cam/2026-11-28.mp4",
        sha256="a" * 64,
    )
    assert rec.duration_seconds == 30 * 60 + 15
    assert rec.duration_display == "00:30:15"


# ---------------------------------------------------------------------------
# Health check Celery task (eager mode)
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_health_check_task_runs(settings):
    from beevision.apps.camera_connectors.tasks import run_health_checks
    from beevision.apps.cameras.models import CameraCredential
    from cryptography.fernet import Fernet

    org, cam = setup_accessible_camera("HC-TASK-001")
    cam.status = CameraStatus.CONNECTED
    cam.save()

    # In test settings CELERY_TASK_ALWAYS_EAGER=True — task runs inline
    settings.CAMERA_CREDENTIAL_ENCRYPTION_KEY = Fernet.generate_key().decode()
    cred = CameraCredential(camera=cam, username="admin", password_encrypted=b"")
    cred.set_password("HealthPass!")
    cred.save()

    result = run_health_checks.apply()
    summary = result.result
    assert isinstance(summary, dict)
    assert summary["checked"] >= 1
    assert summary["reachable"] >= 1


@pytest.mark.django_db
def test_health_check_task_skips_missing_credentials():
    from beevision.apps.camera_connectors.tasks import run_health_checks

    org, cam = setup_accessible_camera("HC-SKIP-001")
    cam.status = CameraStatus.CONNECTED
    cam.save()
    # No CameraCredential created

    result = run_health_checks.apply()
    summary = result.result
    assert summary["skipped_no_credentials"] >= 1


@pytest.mark.django_db
def test_prune_health_checks_task():
    from beevision.apps.camera_connectors.tasks import prune_health_checks
    from beevision.apps.cameras.models import CameraHealthCheck
    from django.utils import timezone
    from datetime import timedelta

    org, cam = setup_accessible_camera("PRUNE-001")
    # Create a health check that is 100 days old
    old_check = CameraHealthCheck.objects.create(
        camera=cam,
        is_reachable=True,
        status="ok",
        checked_at=timezone.now() - timedelta(days=100),
    )
    result = prune_health_checks.apply(kwargs={"days": 90})
    assert result.result >= 1
    assert not CameraHealthCheck.objects.filter(pk=old_check.pk).exists()

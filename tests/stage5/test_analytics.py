"""
Stage 5 — Analytics model registry, event pipeline, review workflow, permission boundaries.
"""

import uuid
from datetime import datetime, timezone as dt_tz

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

from beevision.apps.cameras.models import Camera, CameraStatus, CameraProtocol
from beevision.apps.organizations.models import Organization, OrgType
from beevision.apps.video_analytics.models import (
    AnalyticsConfiguration, AnalyticsEvent, AnalyticsModel,
    DeploymentStatus, ReviewStatus, TaskType,
)
from beevision.apps.video_analytics.services import (
    register_model, deploy_model, retire_model,
    assign_analytics_to_camera, deactivate_configuration,
    ingest_event, review_event,
    get_pending_event_count,
)

User = get_user_model()


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def make_org(code="ANORG"):
    return Organization.objects.create(name=f"Analytics Org {code}", code=code, org_type=OrgType.NATIONAL)

def make_camera(org, code="AN-CAM-001", status=CameraStatus.AUTHORIZED):
    return Camera.objects.create(
        code=code, name="Analytics Camera", organization=org,
        status=status, primary_protocol=CameraProtocol.MOCK,
    )

def make_su(username="ansu"):
    return User.objects.create_superuser(username, f"{username}@t.test", "Pass123!")

def make_model(identifier="bv-test-model", version="1.0.0", task_type=TaskType.MOTION):
    return AnalyticsModel.objects.create(
        identifier=identifier, version=version,
        task_type=task_type, deployment_status=DeploymentStatus.PRODUCTION,
    )

def make_config(camera, model, threshold=0.6):
    su = User.objects.filter(is_superuser=True).first()
    return AnalyticsConfiguration.objects.create(
        model=model, camera=camera, confidence_threshold=str(threshold), is_active=True,
        created_by=su,
    )


# ---------------------------------------------------------------------------
# 5.1 Model registry
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_register_model_creates_entry():
    model = register_model(
        identifier="test-motion", version="0.1.0", task_type=TaskType.MOTION
    )
    assert model.pk is not None
    assert model.deployment_status == DeploymentStatus.REGISTERED


@pytest.mark.django_db
def test_register_model_idempotent():
    m1 = register_model("idem-test", "1.0.0", TaskType.PERSON)
    m2 = register_model("idem-test", "1.0.0", TaskType.PERSON)
    assert m1.pk == m2.pk


@pytest.mark.django_db
def test_deploy_model_requires_permission():
    model = register_model("deploy-test", "1.0.0", TaskType.MOTION)
    plain = User.objects.create_user("nomanage", "nm@t.test", "Pass123!")
    with pytest.raises(PermissionError):
        deploy_model(model, plain)


@pytest.mark.django_db
def test_deploy_model_superuser_succeeds():
    model = register_model("deploy-ok", "1.0.0", TaskType.VEHICLE)
    su = make_su("deploysu")
    result = deploy_model(model, su, DeploymentStatus.PRODUCTION)
    assert result.deployment_status == DeploymentStatus.PRODUCTION


@pytest.mark.django_db
def test_retire_model_deactivates_configs():
    org = make_org("RETORG")
    cam = make_camera(org, "RET-CAM-001")
    model = make_model("retire-me", "1.0.0")
    config = make_config(cam, model)
    assert config.is_active is True

    su = make_su("retsu")
    retire_model(model, su)

    model.refresh_from_db()
    config.refresh_from_db()
    assert model.deployment_status == DeploymentStatus.RETIRED
    assert config.is_active is False


# ---------------------------------------------------------------------------
# 5.1 Configuration assignment
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_assign_analytics_requires_accessible_camera():
    org = make_org("INACC")
    cam = make_camera(org, "INACC-001", status=CameraStatus.REGISTERED)
    model = make_model("assign-test", "1.0.0")
    su = make_su("assignsu")

    config, error = assign_analytics_to_camera(cam, model, su)
    assert config is None
    assert "accessible" in error.lower()


@pytest.mark.django_db
def test_assign_analytics_requires_deployable_model():
    org = make_org("DEPL")
    cam = make_camera(org, "DEPL-001", status=CameraStatus.AUTHORIZED)
    model = AnalyticsModel.objects.create(
        identifier="not-deployed", version="1.0.0",
        task_type=TaskType.MOTION, deployment_status=DeploymentStatus.REGISTERED,
    )
    su = make_su("deplsu")
    config, error = assign_analytics_to_camera(cam, model, su)
    assert config is None
    assert "deployable" in error.lower()


@pytest.mark.django_db
def test_assign_analytics_succeeds():
    org = make_org("ASSOK")
    cam = make_camera(org, "ASSOK-001")
    model = make_model("assign-ok", "1.0.0")
    su = make_su("assoksu")

    config, error = assign_analytics_to_camera(cam, model, su)
    assert error is None
    assert config is not None
    assert config.is_active is True


# ---------------------------------------------------------------------------
# 5.2 Event ingestion
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_ingest_event_above_threshold():
    org = make_org("INGORG")
    cam = make_camera(org, "ING-001")
    model = make_model("ingest-test", "1.0.0")
    config = make_config(cam, model, threshold=0.5)

    event = ingest_event(
        camera_id=str(cam.pk),
        configuration_id=str(config.pk),
        model_identifier=model.identifier,
        model_version=model.version,
        task_type=TaskType.MOTION,
        confidence=0.75,
        occurred_at=datetime.now(tz=dt_tz.utc),
        payload={"motion_area": 1200},
    )
    assert event is not None
    assert event.review_status == ReviewStatus.PENDING
    assert float(event.confidence) == 0.75


@pytest.mark.django_db
def test_ingest_event_below_threshold_discarded():
    org = make_org("DISCORG")
    cam = make_camera(org, "DISC-001")
    model = make_model("discard-test", "1.0.0")
    config = make_config(cam, model, threshold=0.8)

    event = ingest_event(
        camera_id=str(cam.pk),
        configuration_id=str(config.pk),
        model_identifier=model.identifier,
        model_version=model.version,
        task_type=TaskType.MOTION,
        confidence=0.5,     # below 0.8 threshold
        occurred_at=datetime.now(tz=dt_tz.utc),
    )
    assert event is None


@pytest.mark.django_db
def test_ingest_event_inactive_config_discarded():
    org = make_org("INACTORG")
    cam = make_camera(org, "INACT-001")
    model = make_model("inactive-test", "1.0.0")
    su = make_su("inactsu")
    config = make_config(cam, model)
    deactivate_configuration(config, su)

    event = ingest_event(
        camera_id=str(cam.pk),
        configuration_id=str(config.pk),
        model_identifier=model.identifier,
        model_version=model.version,
        task_type=TaskType.MOTION,
        confidence=0.9,
        occurred_at=datetime.now(tz=dt_tz.utc),
    )
    assert event is None


# ---------------------------------------------------------------------------
# 5.3 AI Service client (mock)
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_mock_ai_client_submit_event():
    from beevision.services.ai.client import MockAIServiceClient, DetectionResult

    org = make_org("AIORG")
    cam = make_camera(org, "AI-001")
    model = make_model("ai-test", "1.0.0")
    config = make_config(cam, model)

    client = MockAIServiceClient()
    result = DetectionResult(
        task_type=TaskType.MOTION,
        confidence=0.88,
        payload={"area": 500},
    )
    ok = client.submit_event(str(cam.pk), str(config.pk), model.identifier, model.version, result)
    assert ok is True

    event = AnalyticsEvent.objects.filter(camera=cam).first()
    assert event is not None
    assert float(event.confidence) == 0.88


# ---------------------------------------------------------------------------
# 5.5 Event review
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_review_event_confirm():
    org = make_org("REVORG")
    cam = make_camera(org, "REV-001")
    model = make_model("review-test", "1.0.0")
    config = make_config(cam, model)

    event = ingest_event(
        camera_id=str(cam.pk), configuration_id=str(config.pk),
        model_identifier=model.identifier, model_version=model.version,
        task_type=TaskType.MOTION, confidence=0.9,
        occurred_at=datetime.now(tz=dt_tz.utc),
    )
    su = make_su("revsu")
    reviewed, error = review_event(event, su, "confirm", note="Confirmed motion")

    assert error is None
    assert reviewed.review_status == ReviewStatus.CONFIRMED
    assert reviewed.reviewed_by == su
    assert reviewed.reviewed_at is not None


@pytest.mark.django_db
def test_review_event_dismiss():
    org = make_org("DIMORG")
    cam = make_camera(org, "DIM-001")
    model = make_model("dismiss-test", "1.0.0")
    config = make_config(cam, model)

    event = ingest_event(
        camera_id=str(cam.pk), configuration_id=str(config.pk),
        model_identifier=model.identifier, model_version=model.version,
        task_type=TaskType.MOTION, confidence=0.9,
        occurred_at=datetime.now(tz=dt_tz.utc),
    )
    su = make_su("dimsu")
    reviewed, error = review_event(event, su, "dismiss")
    assert error is None
    assert reviewed.review_status == ReviewStatus.DISMISSED


@pytest.mark.django_db
def test_review_event_already_reviewed_returns_error():
    org = make_org("DBREVORG")
    cam = make_camera(org, "DBREV-001")
    model = make_model("double-rev", "1.0.0")
    config = make_config(cam, model)

    event = ingest_event(
        camera_id=str(cam.pk), configuration_id=str(config.pk),
        model_identifier=model.identifier, model_version=model.version,
        task_type=TaskType.MOTION, confidence=0.9,
        occurred_at=datetime.now(tz=dt_tz.utc),
    )
    su = make_su("dbrevsu")
    review_event(event, su, "confirm")
    _, error = review_event(event, su, "dismiss")
    assert error is not None
    assert "already been reviewed" in error


@pytest.mark.django_db
def test_review_requires_permission():
    org = make_org("PERMREV")
    cam = make_camera(org, "PERM-001")
    model = make_model("perm-rev", "1.0.0")
    config = make_config(cam, model)

    event = ingest_event(
        camera_id=str(cam.pk), configuration_id=str(config.pk),
        model_identifier=model.identifier, model_version=model.version,
        task_type=TaskType.MOTION, confidence=0.9,
        occurred_at=datetime.now(tz=dt_tz.utc),
    )
    plain = User.objects.create_user("noreview", "nr@t.test", "Pass123!")
    _, error = review_event(event, plain, "confirm")
    assert error is not None
    assert "permission" in error.lower()


# ---------------------------------------------------------------------------
# 5.6 AI events never trigger automated actions
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_all_new_events_start_as_pending():
    """Core governance rule: every event is PENDING until a human reviews it."""
    org = make_org("PENDORG")
    cam = make_camera(org, "PEND-001")
    model = make_model("pend-test", "1.0.0")
    config = make_config(cam, model)

    for confidence in [0.6, 0.75, 0.9, 0.99]:
        event = ingest_event(
            camera_id=str(cam.pk), configuration_id=str(config.pk),
            model_identifier=model.identifier, model_version=model.version,
            task_type=TaskType.PERSON, confidence=confidence,
            occurred_at=datetime.now(tz=dt_tz.utc),
        )
        assert event.review_status == ReviewStatus.PENDING, (
            f"Event with confidence={confidence} was not PENDING — automated action is forbidden."
        )


@pytest.mark.django_db
def test_model_stubs_all_registered():
    """The seed migration must have registered all 9 initial models."""
    from beevision.apps.video_analytics.model_stubs import INITIAL_MODELS
    # Seed directly (migration not run in unit tests)
    from beevision.apps.video_analytics.model_stubs import seed_model_registry
    seed_model_registry()

    registered_count = AnalyticsModel.objects.count()
    assert registered_count >= len(INITIAL_MODELS)

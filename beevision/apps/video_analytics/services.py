"""
BeeVision — Video analytics service layer.

All business logic for model registry management, configuration
assignment, and event ingestion/review lives here.
"""

import logging
from typing import Optional

from django.db import transaction
from django.utils import timezone

from .models import (
    AnalyticsConfiguration,
    AnalyticsEvent,
    AnalyticsModel,
    DeploymentStatus,
    ReviewStatus,
    TaskType,
)

logger = logging.getLogger("beevision.video_analytics")


# ---------------------------------------------------------------------------
# Model registry management
# ---------------------------------------------------------------------------

def register_model(
    identifier: str,
    version: str,
    task_type: str,
    description: str = "",
    evaluation_metrics: Optional[dict] = None,
    artifact_uri: str = "",
    requires_gpu: bool = False,
    config_schema: Optional[dict] = None,
) -> AnalyticsModel:
    """
    Register a new analytics model version. Idempotent.
    Does not deploy it — that is a separate deliberate step.
    """
    model, created = AnalyticsModel.objects.get_or_create(
        identifier=identifier,
        version=version,
        defaults={
            "task_type": task_type,
            "description": description,
            "evaluation_metrics": evaluation_metrics or {},
            "artifact_uri": artifact_uri,
            "requires_gpu": requires_gpu,
            "config_schema": config_schema or {},
            "deployment_status": DeploymentStatus.REGISTERED,
        },
    )
    if created:
        logger.info(
            "Analytics model registered",
            extra={"identifier": identifier, "version": version, "task_type": task_type},
        )
    return model


def deploy_model(model: AnalyticsModel, actor, target_status: str = DeploymentStatus.PRODUCTION) -> AnalyticsModel:
    """
    Advance a model to staging or production deployment status.
    Requires 'manage_analytics_model' permission.
    """
    from beevision.apps.accounts.permissions import has_permission
    if not has_permission(actor, "manage_analytics_model"):
        raise PermissionError(f"User {actor.username} cannot deploy analytics models.")

    if target_status not in (DeploymentStatus.STAGING, DeploymentStatus.PRODUCTION):
        raise ValueError(f"Invalid deployment target: {target_status}")

    model.deployment_status = target_status
    model.save(update_fields=["deployment_status", "updated_at"])
    logger.info(
        "Analytics model deployed",
        extra={"identifier": model.identifier, "version": model.version, "status": target_status},
    )
    return model


def retire_model(model: AnalyticsModel, actor) -> AnalyticsModel:
    """Retire a model. Active configurations are deactivated."""
    from beevision.apps.accounts.permissions import has_permission
    if not has_permission(actor, "manage_analytics_model"):
        raise PermissionError(f"User {actor.username} cannot retire analytics models.")

    with transaction.atomic():
        AnalyticsConfiguration.objects.filter(model=model, is_active=True).update(is_active=False)
        model.deployment_status = DeploymentStatus.RETIRED
        model.save(update_fields=["deployment_status", "updated_at"])

    logger.info("Analytics model retired", extra={"identifier": model.identifier})
    return model


# ---------------------------------------------------------------------------
# Configuration management
# ---------------------------------------------------------------------------

def assign_analytics_to_camera(
    camera,
    model: AnalyticsModel,
    actor,
    params: Optional[dict] = None,
    confidence_threshold: float = 0.6,
) -> tuple[Optional[AnalyticsConfiguration], Optional[str]]:
    """
    Assign an analytics model to a camera. Returns (config, error).

    Rules:
      - Camera must be in an accessible (authorized/connected) state.
      - Model must be in STAGING or PRODUCTION status.
      - Actor must hold 'manage_analytics_model' permission.
    """
    from beevision.apps.accounts.permissions import has_permission
    from beevision.apps.cameras.models import CameraStatus

    if not has_permission(actor, "manage_analytics_model"):
        return None, "You do not have permission to configure analytics."

    if not camera.is_accessible:
        return None, f"Camera {camera.code} is not in an accessible state."

    if not model.is_deployable:
        return None, f"Model {model.identifier} v{model.version} is not in a deployable state."

    config = AnalyticsConfiguration.objects.create(
        model=model,
        camera=camera,
        params=params or {},
        confidence_threshold=str(confidence_threshold),
        created_by=actor,
        is_active=True,
    )
    logger.info(
        "Analytics configuration assigned",
        extra={
            "camera_code": camera.code,
            "model": f"{model.identifier}@{model.version}",
            "config_id": str(config.pk),
        },
    )
    return config, None


def deactivate_configuration(config: AnalyticsConfiguration, actor) -> AnalyticsConfiguration:
    """Deactivate an analytics configuration without deleting history."""
    from beevision.apps.accounts.permissions import has_permission
    if not has_permission(actor, "manage_analytics_model"):
        raise PermissionError("Insufficient permission.")
    config.is_active = False
    config.save(update_fields=["is_active", "updated_at"])
    logger.info("Analytics configuration deactivated", extra={"config_id": str(config.pk)})
    return config


# ---------------------------------------------------------------------------
# Event ingestion
# ---------------------------------------------------------------------------

def ingest_event(
    camera_id: str,
    configuration_id: str,
    model_identifier: str,
    model_version: str,
    task_type: str,
    confidence: float,
    occurred_at,
    payload: Optional[dict] = None,
    frame_ref: str = "",
) -> Optional[AnalyticsEvent]:
    """
    Create an AnalyticsEvent from AI Service output.

    Called by the internal ingest API endpoint.
    Returns None on validation failure (logs the problem; does not raise).
    """
    # Validate confidence threshold against the configuration
    try:
        config = AnalyticsConfiguration.objects.select_related("model").get(
            pk=configuration_id, is_active=True
        )
    except AnalyticsConfiguration.DoesNotExist:
        logger.warning(
            "Event ingest: configuration not found or inactive",
            extra={"configuration_id": configuration_id},
        )
        return None

    if float(confidence) < float(config.confidence_threshold):
        # Below threshold — silently discard
        return None

    try:
        from beevision.apps.cameras.models import Camera
        camera = Camera.objects.get(pk=camera_id)
    except Camera.DoesNotExist:
        logger.warning("Event ingest: camera not found", extra={"camera_id": camera_id})
        return None

    event = AnalyticsEvent.objects.create(
        camera=camera,
        configuration=config,
        model_identifier=model_identifier,
        model_version=model_version,
        task_type=task_type,
        confidence=str(round(float(confidence), 4)),
        occurred_at=occurred_at,
        payload=payload or {},
        frame_ref=frame_ref,
        review_status=ReviewStatus.PENDING,
    )
    logger.info(
        "Analytics event ingested",
        extra={
            "event_id": str(event.pk),
            "camera_code": camera.code,
            "task_type": task_type,
            "confidence": confidence,
        },
    )
    return event


# ---------------------------------------------------------------------------
# Event review
# ---------------------------------------------------------------------------

def review_event(
    event: AnalyticsEvent,
    actor,
    action: str,  # "confirm", "dismiss", "escalate"
    note: str = "",
    incident_id: Optional[str] = None,
) -> tuple[AnalyticsEvent, Optional[str]]:
    """
    Record an operator review decision on an analytics event.
    Returns (event, error).
    """
    from beevision.apps.accounts.permissions import has_permission
    if not has_permission(actor, "review_analytics_event"):
        return event, "You do not have permission to review analytics events."

    if event.review_status != ReviewStatus.PENDING:
        return event, f"Event has already been reviewed (status: {event.review_status})."

    status_map = {
        "confirm":  ReviewStatus.CONFIRMED,
        "dismiss":  ReviewStatus.DISMISSED,
        "escalate": ReviewStatus.ESCALATED,
    }
    if action not in status_map:
        return event, f"Unknown review action: {action}. Use confirm, dismiss, or escalate."

    update_fields = ["review_status", "reviewed_by", "reviewed_at", "review_note"]
    event.review_status = status_map[action]
    event.reviewed_by = actor
    event.reviewed_at = timezone.now()
    event.review_note = note

    if action == "escalate" and incident_id:
        try:
            from beevision.apps.incidents.models import Incident
            event.incident = Incident.objects.get(pk=incident_id)
            update_fields.append("incident")
        except Exception:
            pass  # Incident not found — escalate anyway without linking

    event.save(update_fields=update_fields)

    from beevision.apps.audit_logs.services import audit_log
    audit_log(
        action=f"analytics_event_{action}",
        actor=actor,
        object_type="analytics_event",
        object_id=event.pk,
        object_repr=f"{event.camera.code}/{event.task_type}",
        detail={"confidence": str(event.confidence), "note": note[:200]},
    )
    return event, None


# ---------------------------------------------------------------------------
# Dashboard helpers
# ---------------------------------------------------------------------------

def get_pending_event_count(user) -> int:
    """Return count of pending events scoped to the user's organization."""
    from beevision.apps.organizations.services import get_accessible_org_ids
    org_ids = get_accessible_org_ids(user)
    return AnalyticsEvent.objects.filter(
        review_status=ReviewStatus.PENDING,
        camera__organization_id__in=org_ids,
    ).count()


def get_event_counts_by_task(user) -> dict:
    """Return {task_type: count} for pending events in user scope."""
    from django.db.models import Count
    from beevision.apps.organizations.services import get_accessible_org_ids
    org_ids = get_accessible_org_ids(user)
    rows = (
        AnalyticsEvent.objects
        .filter(review_status=ReviewStatus.PENDING, camera__organization_id__in=org_ids)
        .values("task_type")
        .annotate(count=Count("id"))
    )
    return {r["task_type"]: r["count"] for r in rows}

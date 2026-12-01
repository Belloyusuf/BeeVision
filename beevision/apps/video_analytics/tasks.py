"""
BeeVision — Video analytics Celery tasks.
"""

import logging

from celery import shared_task
from django.utils import timezone

logger = logging.getLogger("beevision.video_analytics.tasks")


@shared_task(name="video_analytics.evaluate_notification_rules")
def evaluate_notification_rules_for_event(event_id: str) -> dict:
    """
    Evaluate notification rules against a newly ingested analytics event.

    The notifications app (Stage 6) will register rule evaluators here.
    For Stage 5, this task writes an audit event and logs the action.
    Rules are evaluated asynchronously so the ingest API returns immediately.
    """
    try:
        from beevision.apps.video_analytics.models import AnalyticsEvent
        event = AnalyticsEvent.objects.select_related("camera", "configuration").get(pk=event_id)
    except AnalyticsEvent.DoesNotExist:
        logger.warning("Notification evaluation: event not found", extra={"event_id": event_id})
        return {"status": "event_not_found"}

    logger.info(
        "Evaluating notification rules for analytics event",
        extra={
            "event_id": event_id,
            "camera_code": event.camera.code,
            "task_type": event.task_type,
            "confidence": str(event.confidence),
        },
    )

    from beevision.apps.notifications.services import dispatch_event
    from beevision.apps.notifications.models import EventType

    count = dispatch_event(
        event_type=EventType.AI_EVENT,
        event_data={
            "event_id":    event_id,
            "camera_code": event.camera.code,
            "task_type":   event.task_type,
            "confidence":  str(event.confidence),
            "timestamp":   event.occurred_at.isoformat() if event.occurred_at else "",
        },
        organization_id=str(event.camera.organization_id),
    )

    return {
        "status": "evaluated",
        "event_id": event_id,
        "rules_matched": count,
        "notifications_queued": count,
    }


@shared_task(name="video_analytics.compute_model_metrics")
def compute_model_metrics() -> dict:
    """
    Compute review outcome metrics for all deployed analytics models.
    Runs daily. Used by the model monitoring dashboard.
    """
    from django.db.models import Count, Q
    from beevision.apps.video_analytics.models import AnalyticsModel, AnalyticsEvent, DeploymentStatus

    deployed = AnalyticsModel.objects.filter(
        deployment_status__in=[DeploymentStatus.STAGING, DeploymentStatus.PRODUCTION]
    )

    report = {}
    cutoff = timezone.now() - __import__("datetime").timedelta(days=7)

    for model in deployed:
        events = AnalyticsEvent.objects.filter(
            model_identifier=model.identifier,
            model_version=model.version,
            occurred_at__gte=cutoff,
        )
        totals = events.aggregate(
            total=Count("id"),
            confirmed=Count("id", filter=Q(review_status="confirmed")),
            dismissed=Count("id", filter=Q(review_status="dismissed")),
            escalated=Count("id", filter=Q(review_status="escalated")),
            pending=Count("id", filter=Q(review_status="pending")),
        )
        report[f"{model.identifier}@{model.version}"] = totals

    logger.info("Model metrics computed", extra={"models": len(report)})
    return report


@shared_task(name="video_analytics.cleanup_old_events")
def cleanup_old_events(days: int = 180) -> int:
    """
    Delete reviewed analytics events older than the retention period.
    Pending events (awaiting human review) are NEVER deleted by this task.
    Returns number of records deleted.
    """
    from datetime import timedelta
    from beevision.apps.video_analytics.models import AnalyticsEvent, ReviewStatus

    cutoff = timezone.now() - timedelta(days=days)
    deleted_count, _ = AnalyticsEvent.objects.filter(
        occurred_at__lt=cutoff,
        review_status__in=[ReviewStatus.CONFIRMED, ReviewStatus.DISMISSED],
    ).delete()

    logger.info(
        "Analytics events cleaned up",
        extra={"days": days, "deleted": deleted_count},
    )
    return deleted_count

"""
BeeVision — Stream health monitoring Celery tasks.

Periodic tasks that check every authorized/connected camera and drive
the camera state machine from health check results.
"""

import logging

from celery import shared_task
from django.utils import timezone

logger = logging.getLogger("beevision.camera_connectors.tasks")


@shared_task(name="camera_connectors.run_health_checks")
def run_health_checks() -> dict:
    """
    Run health checks for all cameras in AUTHORIZED or CONNECTED state.

    Runs every 60 seconds (configured in Celery Beat).
    For each camera:
      1. Retrieve credentials (skip if missing)
      2. Run the connector's health_check()
      3. Record a CameraHealthCheck entry (drives state machine)
      4. Queue a notification event if a camera went offline

    Returns a summary dict for logging/monitoring.
    """
    from beevision.apps.cameras.models import Camera, CameraStatus
    from beevision.apps.camera_connectors.services import run_health_check_for_camera

    cameras = Camera.objects.filter(
        is_active=True,
        status__in=[CameraStatus.AUTHORIZED, CameraStatus.CONNECTED],
    ).select_related("organization")

    summary = {
        "checked": 0,
        "reachable": 0,
        "unreachable": 0,
        "skipped_no_credentials": 0,
        "state_changes": 0,
        "started_at": timezone.now().isoformat(),
    }

    for camera in cameras:
        before_status = camera.status

        result = run_health_check_for_camera(camera)
        if result is None:
            summary["skipped_no_credentials"] += 1
            continue

        summary["checked"] += 1
        if result.is_reachable:
            summary["reachable"] += 1
        else:
            summary["unreachable"] += 1

        camera.refresh_from_db()
        if camera.status != before_status:
            summary["state_changes"] += 1
            logger.info(
                "Camera state changed by health check",
                extra={
                    "camera_code": camera.code,
                    "old_status": before_status,
                    "new_status": camera.status,
                },
            )
            # Queue notification for offline transitions
            if camera.status == CameraStatus.OFFLINE:
                _queue_camera_offline_notification(camera)

    summary["completed_at"] = timezone.now().isoformat()
    logger.info("Health check cycle complete", extra=summary)
    return summary


@shared_task(name="camera_connectors.prune_health_checks")
def prune_health_checks(days: int = 90) -> int:
    """
    Delete health check records older than the retention period.
    Default: 90 days. Runs daily.
    Returns the number of records deleted.
    """
    from datetime import timedelta
    from beevision.apps.cameras.models import CameraHealthCheck

    cutoff = timezone.now() - timedelta(days=days)
    deleted_count, _ = CameraHealthCheck.objects.filter(
        checked_at__lt=cutoff
    ).delete()

    logger.info(
        "Health checks pruned",
        extra={"days": days, "deleted": deleted_count},
    )
    return deleted_count


def _queue_camera_offline_notification(camera) -> None:
    """Queue a camera offline notification via the notification rule engine."""
    from beevision.apps.audit_logs.services import audit_log
    from beevision.apps.notifications.tasks import dispatch_event_task
    from beevision.apps.notifications.models import EventType

    audit_log(
        action="camera_offline",
        object_type="camera",
        object_id=camera.pk,
        object_repr=camera.code,
        detail={
            "previous_status": "connected",
            "detected_by": "health_monitor",
            "timestamp": timezone.now().isoformat(),
        },
    )
    dispatch_event_task.delay(
        EventType.CAMERA_OFFLINE,
        {
            "camera_code": camera.code,
            "location": str(camera.location) if camera.location else "",
            "timestamp": timezone.now().isoformat(),
        },
        str(camera.organization_id),
    )
    logger.warning("Camera OFFLINE notification dispatched", extra={"camera_code": camera.code})

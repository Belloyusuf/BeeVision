"""
BeeVision — Celery Beat schedule setup.

Called by a data migration to register periodic tasks in
django_celery_beat. Idempotent — safe to re-run.
"""

import logging

from django_celery_beat.models import IntervalSchedule, PeriodicTask

logger = logging.getLogger("beevision.camera_connectors.beat")


def setup_default_schedules() -> dict:
    """
    Create the default periodic task schedule:
      - Health checks: every 60 seconds
      - Health check pruning: every 24 hours
    """
    created = {}

    # --- Health checks: 60s interval ---
    health_schedule, _ = IntervalSchedule.objects.get_or_create(
        every=60,
        period=IntervalSchedule.SECONDS,
    )
    _, was_created = PeriodicTask.objects.get_or_create(
        name="Camera health checks (60s)",
        defaults={
            "task": "camera_connectors.run_health_checks",
            "interval": health_schedule,
            "enabled": True,
            "description": "Runs connector health checks for all authorized cameras.",
        },
    )
    created["health_checks"] = was_created

    # --- Pruning: 24h interval ---
    prune_schedule, _ = IntervalSchedule.objects.get_or_create(
        every=24,
        period=IntervalSchedule.HOURS,
    )
    _, was_created = PeriodicTask.objects.get_or_create(
        name="Prune health checks (daily)",
        defaults={
            "task": "camera_connectors.prune_health_checks",
            "interval": prune_schedule,
            "enabled": True,
            "description": "Deletes health check records older than 90 days.",
        },
    )
    created["health_check_pruning"] = was_created

    logger.info("Default beat schedules ensured", extra=created)
    return created

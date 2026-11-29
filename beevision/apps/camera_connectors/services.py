"""
BeeVision — Camera connector service layer.

Bridges the connector framework with the camera model's service layer.
All calls to connectors go through here — never directly from views.
"""

import logging
from typing import Optional

from beevision.apps.cameras.models import Camera, CameraStatus
from beevision.apps.cameras.services import (
    get_camera_credentials,
    record_health_check,
    transition_camera_status,
)

from .base import ConnectionTestResult, HealthCheckResult
from .factory import get_connector_for_camera

logger = logging.getLogger("beevision.camera_connectors.services")


def test_camera_connection(camera: Camera, actor) -> ConnectionTestResult:
    """
    Run a connection test against a camera using its stored credentials.
    Updates camera status to DISCOVERED on first successful contact.
    Requires actor to hold 'view_camera_credentials' permission.
    """
    try:
        credential = get_camera_credentials(camera, actor)
    except (PermissionError, ValueError) as exc:
        return ConnectionTestResult(success=False, error=str(exc))

    connector = get_connector_for_camera(camera)
    result = connector.test_connection(str(camera.pk), credential)

    if result.success and camera.status == CameraStatus.REGISTERED:
        try:
            transition_camera_status(
                camera, CameraStatus.DISCOVERED,
                reason="Connection test succeeded",
            )
        except ValueError:
            pass  # Already past discovered — no action needed

        # Update camera metadata if manufacturer/model discovered
        updates = {}
        if result.manufacturer and not camera.manufacturer:
            updates["manufacturer"] = result.manufacturer
        if result.model and not camera.model:
            updates["model"] = result.model
        if updates:
            for field, value in updates.items():
                setattr(camera, field, value)
            camera.save(update_fields=list(updates.keys()) + ["updated_at"])

    logger.info(
        "Camera connection test completed",
        extra={
            "camera_code": camera.code,
            "success": result.success,
            "latency_ms": result.latency_ms,
        },
    )
    return result


def run_health_check_for_camera(camera: Camera) -> Optional[HealthCheckResult]:
    """
    Run a health check for a camera. Called by the Celery beat task.

    Returns None if credentials are unavailable (the check is skipped
    rather than failing — missing credentials is a configuration problem,
    not a camera outage).
    """
    from django.contrib.auth import get_user_model
    from beevision.apps.cameras.models import CameraCredential

    try:
        credential = CameraCredential.objects.get(camera=camera)
    except CameraCredential.DoesNotExist:
        logger.warning(
            "Health check skipped — no credentials",
            extra={"camera_code": camera.code},
        )
        return None

    connector = get_connector_for_camera(camera)
    result = connector.health_check(str(camera.pk), credential)

    # Determine health status string
    if not result.is_reachable:
        status = "offline"
    elif result.packet_loss_pct and result.packet_loss_pct > 5.0:
        status = "degraded"
    else:
        status = "ok"

    record_health_check(
        camera=camera,
        is_reachable=result.is_reachable,
        status=status,
        stream_resolution=result.resolution or "",
        fps=result.fps,
        packet_loss_pct=result.packet_loss_pct,
        detail={"latency_ms": result.latency_ms, "error": result.error},
    )

    return result

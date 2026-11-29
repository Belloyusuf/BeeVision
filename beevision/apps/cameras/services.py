"""
BeeVision — Camera service layer.

All camera business logic lives here. Views and APIs call these functions.
The state machine transitions are enforced here, not in models or views.
"""

import logging
from typing import Optional

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from .models import Camera, CameraCredential, CameraHealthCheck, CameraStatus

logger = logging.getLogger("beevision.cameras")
User = get_user_model()


# ---------------------------------------------------------------------------
# State machine transitions
# ---------------------------------------------------------------------------

# Valid transitions: (from_status, to_status)
VALID_TRANSITIONS: set[tuple[str, str]] = {
    # Lifecycle forward
    (CameraStatus.REGISTERED,            CameraStatus.DISCOVERED),
    (CameraStatus.REGISTERED,            CameraStatus.AUTHORIZATION_PENDING),
    (CameraStatus.DISCOVERED,            CameraStatus.AUTHORIZATION_PENDING),
    (CameraStatus.AUTHORIZATION_PENDING, CameraStatus.AUTHORIZED),
    (CameraStatus.AUTHORIZED,            CameraStatus.CONNECTED),
    # Health monitor
    (CameraStatus.CONNECTED,             CameraStatus.OFFLINE),
    (CameraStatus.OFFLINE,               CameraStatus.CONNECTED),
    (CameraStatus.AUTHORIZED,            CameraStatus.OFFLINE),
    # Admin actions
    (CameraStatus.REGISTERED,            CameraStatus.DISABLED),
    (CameraStatus.DISCOVERED,            CameraStatus.DISABLED),
    (CameraStatus.AUTHORIZATION_PENDING, CameraStatus.DISABLED),
    (CameraStatus.AUTHORIZED,            CameraStatus.DISABLED),
    (CameraStatus.CONNECTED,             CameraStatus.DISABLED),
    (CameraStatus.OFFLINE,               CameraStatus.DISABLED),
    # Protocol incompatibility
    (CameraStatus.REGISTERED,            CameraStatus.UNSUPPORTED),
    (CameraStatus.DISCOVERED,            CameraStatus.UNSUPPORTED),
    # Re-enable
    (CameraStatus.DISABLED,              CameraStatus.REGISTERED),
    # Authorization rejection returns to registered
    (CameraStatus.AUTHORIZATION_PENDING, CameraStatus.REGISTERED),
}


def transition_camera_status(
    camera: Camera,
    new_status: str,
    actor: Optional[User] = None,
    reason: str = "",
) -> Camera:
    """
    Transition a camera to a new status, enforcing valid state machine transitions.

    Raises ValueError for invalid transitions.
    Returns the updated Camera instance.
    """
    if (camera.status, new_status) not in VALID_TRANSITIONS:
        raise ValueError(
            f"Invalid camera status transition: {camera.status} → {new_status} "
            f"for camera {camera.code}."
        )

    old_status = camera.status
    camera.status = new_status

    if new_status == CameraStatus.AUTHORIZED and actor:
        camera.authorized_at = timezone.now()
        camera.authorized_by = actor

    if new_status == CameraStatus.CONNECTED:
        camera.last_successful_connection = timezone.now()

    camera.save(update_fields=["status", "authorized_at", "authorized_by",
                                "last_successful_connection", "updated_at"])

    logger.info(
        "Camera status transition",
        extra={
            "camera_id": str(camera.pk),
            "camera_code": camera.code,
            "old_status": old_status,
            "new_status": new_status,
            "actor": str(actor.pk) if actor else "system",
            "reason": reason,
        },
    )
    return camera


# ---------------------------------------------------------------------------
# Authorization workflow
# ---------------------------------------------------------------------------

def submit_authorization_request(camera: Camera, actor: User, reference: str = "") -> Camera:
    """
    Submit a camera for authorization review.
    Transitions: registered/discovered → authorization_pending.
    """
    camera = transition_camera_status(
        camera, CameraStatus.AUTHORIZATION_PENDING, actor=actor
    )
    if reference:
        camera.authorization_reference = reference
        camera.save(update_fields=["authorization_reference", "updated_at"])
    return camera


def approve_authorization(
    camera: Camera,
    authorizer: User,
    reference: str = "",
) -> Camera:
    """
    Approve a camera authorization request.
    Requires the authorizer to hold 'authorize_camera' permission.
    """
    from beevision.apps.accounts.permissions import has_permission
    if not has_permission(authorizer, "authorize_camera"):
        raise PermissionError(
            f"User {authorizer.username} does not have permission to authorize cameras."
        )
    if reference:
        camera.authorization_reference = reference
        camera.save(update_fields=["authorization_reference", "updated_at"])
    return transition_camera_status(
        camera, CameraStatus.AUTHORIZED, actor=authorizer
    )


def reject_authorization(camera: Camera, actor: User, reason: str = "") -> Camera:
    """Return a camera from authorization_pending back to registered."""
    return transition_camera_status(
        camera, CameraStatus.REGISTERED, actor=actor, reason=reason
    )


def disable_camera(camera: Camera, actor: User, reason: str = "") -> Camera:
    """Disable a camera. Any status → disabled."""
    return transition_camera_status(
        camera, CameraStatus.DISABLED, actor=actor, reason=reason
    )


# ---------------------------------------------------------------------------
# Credential management
# ---------------------------------------------------------------------------

@transaction.atomic
def set_camera_credentials(
    camera: Camera,
    actor: User,
    username: str,
    password: str,
    rtsp_url: str = "",
    onvif_device_url: str = "",
    http_port: int = 80,
) -> CameraCredential:
    """
    Create or update camera credentials.
    Requires the actor to hold 'change_camera_credentials' permission.
    Password is encrypted before storage — plaintext is not persisted.
    """
    from beevision.apps.accounts.permissions import has_permission
    if not has_permission(actor, "change_camera_credentials"):
        raise PermissionError(
            f"User {actor.username} does not have permission to change camera credentials."
        )

    credential, _ = CameraCredential.objects.get_or_create(
        camera=camera,
        defaults={"password_encrypted": b"", "updated_by": actor},
    )
    credential.username = username
    credential.set_password(password)
    credential.rtsp_url = rtsp_url
    credential.onvif_device_url = onvif_device_url
    credential.http_port = http_port
    credential.updated_by = actor
    credential.save()

    logger.info(
        "Camera credentials updated",
        extra={"camera_id": str(camera.pk), "actor": str(actor.pk)},
    )
    return credential


def get_camera_credentials(camera: Camera, actor: User) -> CameraCredential:
    """
    Retrieve camera credentials. Requires 'view_camera_credentials' permission.
    Returns the CameraCredential object (password still encrypted in the object;
    call credential.get_password() where the plaintext is explicitly needed).
    """
    from beevision.apps.accounts.permissions import has_permission
    if not has_permission(actor, "view_camera_credentials"):
        raise PermissionError(
            f"User {actor.username} does not have permission to view camera credentials."
        )
    try:
        return camera.credential
    except CameraCredential.DoesNotExist:
        raise ValueError(f"No credentials stored for camera {camera.code}.")


# ---------------------------------------------------------------------------
# Health monitoring
# ---------------------------------------------------------------------------

def record_health_check(
    camera: Camera,
    is_reachable: bool,
    status: str,
    stream_resolution: str = "",
    fps: Optional[int] = None,
    packet_loss_pct: Optional[float] = None,
    detail: Optional[dict] = None,
) -> CameraHealthCheck:
    """
    Record a health check result and update the camera status accordingly.
    Called by the Celery health monitor task.
    """
    check = CameraHealthCheck.objects.create(
        camera=camera,
        is_reachable=is_reachable,
        stream_resolution=stream_resolution,
        fps_reported=fps,
        packet_loss_pct=packet_loss_pct,
        status=status,
        detail=detail or {},
    )

    # Drive state machine from health check results
    if not is_reachable and camera.status == CameraStatus.CONNECTED:
        try:
            transition_camera_status(camera, CameraStatus.OFFLINE, reason="Health check failed")
        except ValueError:
            pass  # Already transitioning; log and continue

    elif is_reachable and camera.status == CameraStatus.OFFLINE:
        try:
            transition_camera_status(camera, CameraStatus.CONNECTED, reason="Health check recovered")
        except ValueError:
            pass

    return check


def get_camera_status_counts() -> dict[str, int]:
    """
    Return a dict of {status: count} for all cameras.
    Used by the dashboard summary widget.
    """
    from django.db.models import Count
    counts = (
        Camera.objects
        .filter(is_active=True)
        .values("status")
        .annotate(count=Count("id"))
    )
    result = {s: 0 for s in CameraStatus.values}
    for row in counts:
        result[row["status"]] = row["count"]
    return result

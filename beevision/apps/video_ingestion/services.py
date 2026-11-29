"""
BeeVision — Video ingestion service layer.

Coordinates stream lifecycle between:
  - The camera model (authorization check)
  - The camera connector (credential retrieval + RTSP URL)
  - The Video Service client (HLS delivery)
  - The StreamSession model (audit and state tracking)

Security rules enforced here:
  1. Camera must be in AUTHORIZED or CONNECTED state.
  2. Requesting user must hold 'view_stream' permission.
  3. User's org must have access to the camera.
  4. Stream tokens are issued by the Video Service — not by Django.
  5. Every stream session is audit-logged.
"""

import logging
from typing import Optional

from django.conf import settings

from beevision.apps.accounts.permissions import has_permission
from beevision.apps.audit_logs.services import audit_stream_access
from beevision.apps.cameras.models import Camera
from beevision.apps.cameras.services import get_camera_credentials
from beevision.apps.camera_connectors.factory import get_connector_for_camera
from beevision.services.video.client import get_video_service_client, StreamToken

from .models import StreamSession, StreamSessionState

logger = logging.getLogger("beevision.video_ingestion")


def request_stream(
    request,
    camera: Camera,
    profile_token: str = "main",
) -> tuple[Optional[StreamSession], Optional[str]]:
    """
    Start or resume a stream session for an operator.

    Returns (session, error_message).
    On success: (StreamSession, None)
    On failure: (None, reason_string)

    The caller should redirect the browser to the stream_url in the
    returned session — no video data passes through Django.
    """
    user = request.user

    # --- Authorization checks ---
    if not has_permission(user, "view_stream"):
        return None, "You do not have permission to view streams."

    if not camera.is_accessible:
        return None, (
            f"Camera '{camera.code}' is not currently accessible "
            f"(status: {camera.status}). Authorization and connection required."
        )

    # Org scope check
    from beevision.apps.organizations.services import get_accessible_org_ids
    if camera.organization_id not in get_accessible_org_ids(user):
        return None, "You do not have access to this camera."

    # --- Get RTSP URL via connector ---
    try:
        credential = get_camera_credentials(camera, user)
    except (PermissionError, ValueError) as exc:
        return None, str(exc)

    connector = get_connector_for_camera(camera)
    rtsp_url = connector.get_stream_url(str(camera.pk), credential, profile_token)
    if not rtsp_url:
        return None, f"Could not obtain a stream URL for camera '{camera.code}'."

    # --- Create session record ---
    session = StreamSession.objects.create(
        camera=camera,
        requested_by=user,
        profile_token=profile_token,
    )

    # --- Request stream from Video Service ---
    video_client = get_video_service_client()
    result = video_client.start_stream(
        camera_code=camera.code,
        rtsp_url=rtsp_url,
        profile_token=profile_token,
    )

    if not result.success:
        session.mark_failed(result.error or "Video Service rejected stream request")
        logger.warning(
            "Stream start failed",
            extra={"camera_code": camera.code, "error": result.error},
        )
        return None, result.error or "Failed to start stream."

    session.mark_active(
        stream_url=result.stream_url or "",
        video_service_session_id=result.stream_session_id or "",
    )

    # --- Audit ---
    audit_stream_access(request, camera, session.pk)

    logger.info(
        "Stream session started",
        extra={
            "camera_code": camera.code,
            "session_id": str(session.pk),
            "user": user.username,
        },
    )
    return session, None


def end_stream(session: StreamSession, actor) -> bool:
    """Stop a stream session and notify the Video Service."""
    if session.state == StreamSessionState.ENDED:
        return True

    video_client = get_video_service_client()
    if session.video_service_session_id:
        video_client.stop_stream(session.video_service_session_id)

    session.mark_ended()
    logger.info(
        "Stream session ended",
        extra={
            "session_id": str(session.pk),
            "camera_code": session.camera.code,
            "actor": getattr(actor, "username", "system"),
        },
    )
    return True


def get_stream_token(session: StreamSession) -> Optional[StreamToken]:
    """
    Request a fresh short-lived token for the browser to access the stream.
    Called when the existing token is about to expire.
    """
    if session.state != StreamSessionState.ACTIVE:
        return None

    ttl = getattr(settings, "BEEVISION_STREAM_TOKEN_TTL", 900)
    video_client = get_video_service_client()
    return video_client.request_stream_token(
        session.video_service_session_id, ttl_seconds=ttl
    )


def get_active_sessions_for_camera(camera: Camera):
    """Return all active stream sessions for a camera."""
    return StreamSession.objects.filter(
        camera=camera,
        state__in=[StreamSessionState.STARTING, StreamSessionState.ACTIVE],
    )

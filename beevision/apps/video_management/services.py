"""
BeeVision — Video management service layer.
"""

import logging
from typing import Optional

from django.utils import timezone

from .models import CameraLayout, Recording, StreamProfileConfig

logger = logging.getLogger("beevision.video_management")


# ---------------------------------------------------------------------------
# Stream profile configs
# ---------------------------------------------------------------------------

def seed_default_stream_profiles() -> int:
    """
    Create the default stream profile configurations if they don't exist.
    Called by a data migration. Idempotent.
    """
    defaults = [
        ("Standard 1080p", "main", 1920, 1080, 25, 2000, "h264", 50),
        ("Sub-stream 480p", "sub", 640, 480, 15, 500, "h264", 30),
        ("High-quality 1080p", "main", 1920, 1080, 25, 4000, "h265", 50),
        ("Analytics feed", "sub", 640, 480, 10, 400, "h264", 20),
    ]
    created = 0
    for name, source, w, h, fps, bitrate, codec, gop in defaults:
        _, was_created = StreamProfileConfig.objects.get_or_create(
            name=name,
            defaults={
                "source": source, "width": w, "height": h,
                "fps": fps, "bitrate_kbps": bitrate,
                "codec": codec, "gop_frames": gop,
            },
        )
        if was_created:
            created += 1
    logger.info(f"Seeded {created} default stream profiles")
    return created


def get_profiles_for_dropdown() -> list[dict]:
    """Return active profiles as simple dicts for template dropdowns."""
    return list(
        StreamProfileConfig.objects
        .filter(is_active=True)
        .values("id", "name", "source", "resolution_str")
    ) if hasattr(StreamProfileConfig, "resolution_str") else [
        {"id": p.pk, "name": str(p), "source": p.source}
        for p in StreamProfileConfig.objects.filter(is_active=True)
    ]


# ---------------------------------------------------------------------------
# Camera layouts
# ---------------------------------------------------------------------------

def get_or_create_default_layout(user) -> CameraLayout:
    """Return the user's default layout, creating an empty 2×2 if none exists."""
    layout = CameraLayout.objects.filter(user=user, is_default=True).first()
    if layout:
        return layout
    return CameraLayout.objects.create(
        user=user,
        name="My Layout",
        grid="2x2",
        cameras=[[], [], [], []],
        is_default=True,
    )


def save_layout(
    user,
    name: str,
    grid: str,
    cameras: list[str],
    make_default: bool = True,
) -> tuple[Optional[CameraLayout], Optional[str]]:
    """
    Create or update a camera layout.
    Validates that the camera count matches the grid capacity.
    Returns (layout, error).
    """
    # Validate grid
    mapping = {"1x1": 1, "2x2": 4, "2x3": 6, "3x3": 9, "4x4": 16}
    if grid not in mapping:
        return None, f"Unknown grid size: {grid}"

    expected = mapping[grid]
    cameras = cameras[:expected] if cameras else []
    # Pad with empty strings for unfilled slots
    while len(cameras) < expected:
        cameras.append("")

    # Verify referenced cameras are accessible to this user
    from beevision.apps.cameras.models import Camera
    from beevision.apps.organizations.services import get_accessible_org_ids
    from beevision.apps.accounts.permissions import has_permission

    if not has_permission(user, "view_camera"):
        return None, "You do not have permission to manage layouts."

    org_ids = get_accessible_org_ids(user)
    cam_uuids = [c for c in cameras if c]  # remove empty slots
    valid_camera_ids = set(
        Camera.objects
        .filter(id__in=cam_uuids, organization_id__in=org_ids, is_active=True)
        .values_list("pk", flat=True)
    )

    for cam in cam_uuids:
        import uuid as uuid_mod
        try:
            if uuid_mod.UUID(cam) not in valid_camera_ids:
                return None, f"Camera {cam} is not accessible to you."
        except ValueError:
            return None, f"Invalid camera reference: {cam}"

    layout, _ = CameraLayout.objects.update_or_create(
        user=user,
        name=name,
        defaults={"grid": grid, "cameras": cameras},
    )

    if make_default:
        layout.set_as_default()

    logger.info(
        "Camera layout saved",
        extra={"user": user.username, "layout": name, "grid": grid},
    )
    return layout, None


# ---------------------------------------------------------------------------
# Recording search
# ---------------------------------------------------------------------------

def search_recordings(
    camera,
    start_time,
    end_time,
):
    """
    Return recordings for a camera overlapping the given time window.
    Used by the playback UI to list available segments.
    """
    qs = Recording.objects.filter(camera=camera)
    if start_time:
        qs = qs.filter(ended_at__gte=start_time)
    if end_time:
        qs = qs.filter(started_at__lte=end_time)
    return qs.order_by("started_at")


def find_best_recording_for_time(camera, timestamp) -> Optional[Recording]:
    """Return the recording containing a specific timestamp, if any."""
    return (
        Recording.objects
        .filter(
            camera=camera,
            started_at__lte=timestamp,
        )
        .filter(
            models_q(ended_at__gte=timestamp) | models_q(ended_at__isnull=True)
        )
        .order_by("-started_at")
        .first()
    )


def models_q(*args, **kwargs):
    from django.db.models import Q
    return Q(*args, **kwargs)

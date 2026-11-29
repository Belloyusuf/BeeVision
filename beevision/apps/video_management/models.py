"""
BeeVision — Video management models.

Three models:
  StreamProfileConfig  — reusable stream quality configurations
  CameraLayout         — operator wall layout (1/4/9/16 cameras)
  Recording            — metadata for stored recordings (files in S3)
"""

import uuid

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class GridSize(models.TextChoices):
    ONE   = "1x1",  _("1×1  (single)")
    FOUR  = "2x2",  _("2×2  (4 cameras)")
    SIX   = "2x3",  _("2×3  (6 cameras)")
    NINE  = "3x3",  _("3×3  (9 cameras)")
    SIXTEEN = "4x4", _("4×4  (16 cameras)")


class VideoCodec(models.TextChoices):
    H264 = "h264", "H.264"
    H265 = "h265", "H.265"


class StreamSource(models.TextChoices):
    MAIN = "main", _("Main stream")
    SUB  = "sub",  _("Sub stream")


# ---------------------------------------------------------------------------
# Stream Profile Configuration
# ---------------------------------------------------------------------------

class StreamProfileConfig(models.Model):
    """
    A reusable stream quality configuration.
    Assigned to cameras to control what quality the Video Service requests.
    """

    id   = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, unique=True, verbose_name=_("name"))

    source      = models.CharField(max_length=5,  choices=StreamSource.choices, default=StreamSource.MAIN)
    width       = models.PositiveSmallIntegerField(default=1920, verbose_name=_("width px"))
    height      = models.PositiveSmallIntegerField(default=1080, verbose_name=_("height px"))
    fps         = models.PositiveSmallIntegerField(default=25,   verbose_name=_("frames per second"))
    bitrate_kbps = models.PositiveIntegerField(default=2000,     verbose_name=_("bitrate kbps"))
    codec       = models.CharField(max_length=5,  choices=VideoCodec.choices, default=VideoCodec.H264)
    gop_frames  = models.PositiveSmallIntegerField(
        default=50,
        verbose_name=_("GOP size (frames)"),
        help_text=_("Group of pictures size. Lower = faster seek but higher bandwidth."),
    )

    is_active   = models.BooleanField(default=True)
    created_at  = models.DateTimeField(auto_now_add=True)
    updated_at  = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("stream profile config")
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.width}×{self.height} @ {self.fps}fps {self.codec})"

    @property
    def resolution(self) -> str:
        return f"{self.width}x{self.height}"

    @property
    def estimated_bitrate_mbps(self) -> float:
        return round(self.bitrate_kbps / 1000, 2)


# ---------------------------------------------------------------------------
# Camera Layout
# ---------------------------------------------------------------------------

class CameraLayout(models.Model):
    """
    An operator's saved multi-camera wall layout.
    Stores an ordered list of camera UUIDs for the grid slots.
    """

    id   = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="camera_layouts",
        verbose_name=_("user"),
    )
    name = models.CharField(max_length=100, verbose_name=_("layout name"))
    grid = models.CharField(max_length=5, choices=GridSize.choices, default=GridSize.FOUR)

    # Ordered list of camera UUIDs (as strings). Null slots are empty strings.
    # max_cameras: 16 slots × 36 chars UUID + commas = well within JSON field
    cameras = models.JSONField(
        default=list,
        verbose_name=_("camera UUIDs"),
        help_text=_("Ordered list of camera UUIDs for each grid slot."),
    )

    is_default  = models.BooleanField(
        default=False,
        verbose_name=_("default layout"),
        help_text=_("Shown when the operator opens the live view."),
    )
    created_at  = models.DateTimeField(auto_now_add=True)
    updated_at  = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("camera layout")
        verbose_name_plural = _("camera layouts")
        ordering = ["-is_default", "name"]
        # Only one default layout per user
        constraints = [
            models.UniqueConstraint(
                fields=["user", "is_default"],
                condition=models.Q(is_default=True),
                name="unique_default_layout_per_user",
            )
        ]

    def __str__(self) -> str:
        return f"{self.user.username}: {self.name} ({self.grid})"

    @property
    def max_cameras(self) -> int:
        mapping = {"1x1": 1, "2x2": 4, "2x3": 6, "3x3": 9, "4x4": 16}
        return mapping.get(self.grid, 4)

    def set_as_default(self) -> None:
        """Make this layout the default, clearing any existing default for the user."""
        CameraLayout.objects.filter(user=self.user, is_default=True).update(is_default=False)
        self.is_default = True
        self.save(update_fields=["is_default", "updated_at"])


# ---------------------------------------------------------------------------
# Recording
# ---------------------------------------------------------------------------

class Recording(models.Model):
    """
    Metadata for a stored video recording.
    The actual file lives in object storage (MinIO/S3).
    This record is the index — never the file itself.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    camera     = models.ForeignKey(
        "cameras.Camera",
        on_delete=models.PROTECT,
        related_name="recordings",
        verbose_name=_("camera"),
    )
    started_at = models.DateTimeField(db_index=True, verbose_name=_("recording start"))
    ended_at   = models.DateTimeField(null=True, blank=True, verbose_name=_("recording end"))

    # Storage reference
    storage_key = models.CharField(
        max_length=500,
        verbose_name=_("storage key"),
        help_text=_("S3 object key. Never expose directly — generate presigned URLs."),
    )
    file_size_bytes = models.BigIntegerField(default=0, verbose_name=_("file size (bytes)"))

    # Technical metadata
    codec      = models.CharField(max_length=5,  choices=VideoCodec.choices, default=VideoCodec.H264)
    resolution = models.CharField(max_length=20, blank=True)
    fps        = models.PositiveSmallIntegerField(null=True, blank=True)
    sha256     = models.CharField(
        max_length=64,
        blank=True,
        verbose_name=_("SHA-256 hash"),
        help_text=_("Computed at ingest time. Verified on every access."),
    )

    # Retention
    retention_until = models.DateTimeField(null=True, blank=True, db_index=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("recording")
        verbose_name_plural = _("recordings")
        ordering = ["-started_at"]
        indexes = [
            models.Index(fields=["camera", "-started_at"]),
            models.Index(fields=["retention_until"]),
        ]

    def __str__(self) -> str:
        return (
            f"{self.camera.code}: "
            f"{self.started_at:%Y-%m-%d %H:%M} → "
            f"{self.ended_at:%H:%M}" if self.ended_at else f"{self.started_at:%Y-%m-%d %H:%M} (ongoing)"
        )

    @property
    def duration_seconds(self) -> float | None:
        if self.ended_at:
            return (self.ended_at - self.started_at).total_seconds()
        return None

    @property
    def duration_display(self) -> str:
        secs = self.duration_seconds
        if secs is None:
            return "ongoing"
        mins, s = divmod(int(secs), 60)
        h, m = divmod(mins, 60)
        return f"{h:02d}:{m:02d}:{s:02d}"

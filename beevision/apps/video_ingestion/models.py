"""
BeeVision — Video ingestion models.

StreamSession tracks each live-view activation: who requested it,
which camera, what profile, and what the Video Service returned.

Frame data and encoded video NEVER live in this model.
Only metadata and coordination state.
"""

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class StreamSessionState(models.TextChoices):
    STARTING = "starting", _("Starting")
    ACTIVE   = "active",   _("Active")
    FAILED   = "failed",   _("Failed")
    ENDED    = "ended",    _("Ended")


class StreamSession(models.Model):
    """
    A single live-stream viewing session.

    Created when an operator requests a stream.
    Ended when the operator closes the player or the token expires.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    camera = models.ForeignKey(
        "cameras.Camera",
        on_delete=models.PROTECT,
        related_name="stream_sessions",
        verbose_name=_("camera"),
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="stream_sessions",
        verbose_name=_("requested by"),
    )
    profile_token = models.CharField(
        max_length=50,
        default="main",
        verbose_name=_("stream profile token"),
    )

    # Video Service session reference
    video_service_session_id = models.CharField(
        max_length=100,
        blank=True,
        db_index=True,
        verbose_name=_("video service session ID"),
        help_text=_("Session ID on the Video Service side."),
    )
    stream_url = models.TextField(
        blank=True,
        verbose_name=_("stream URL"),
        help_text=_("HLS playlist URL — served by Video Service, not Django."),
    )

    state          = models.CharField(max_length=10, choices=StreamSessionState.choices, default=StreamSessionState.STARTING, db_index=True)
    failure_reason = models.CharField(max_length=300, blank=True)

    started_at = models.DateTimeField(auto_now_add=True)
    ended_at   = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = _("stream session")
        verbose_name_plural = _("stream sessions")
        ordering = ["-started_at"]
        indexes = [
            models.Index(fields=["camera", "-started_at"]),
            models.Index(fields=["requested_by", "-started_at"]),
            models.Index(fields=["state"]),
        ]

    def __str__(self) -> str:
        return (
            f"{self.camera.code} → {self.requested_by.username} "
            f"[{self.state}] @ {self.started_at:%Y-%m-%d %H:%M}"
        )

    @property
    def duration_seconds(self) -> float | None:
        if self.ended_at:
            return (self.ended_at - self.started_at).total_seconds()
        return None

    def mark_active(self, stream_url: str, video_service_session_id: str) -> None:
        self.state = StreamSessionState.ACTIVE
        self.stream_url = stream_url
        self.video_service_session_id = video_service_session_id
        self.save(update_fields=["state", "stream_url", "video_service_session_id"])

    def mark_failed(self, reason: str) -> None:
        self.state = StreamSessionState.FAILED
        self.failure_reason = reason[:300]
        self.save(update_fields=["state", "failure_reason"])

    def mark_ended(self) -> None:
        self.state = StreamSessionState.ENDED
        self.ended_at = timezone.now()
        self.save(update_fields=["state", "ended_at"])

"""
BeeVision — Maps models.

CameraSighting: records when a subject/object was observed at a camera
at a specific time. This is NOT a person's GPS location — it is an
event at a camera's known location.

This distinction is enforced at the model level and in every template
that displays sightings.
"""

import uuid

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class CameraSighting(models.Model):
    """
    An observed event at a known camera location.

    IMPORTANT: The coordinates of this record are the CAMERA's coordinates,
    not the subject's location. BeeVision never infers a person's GPS
    position from a camera sighting.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    camera = models.ForeignKey(
        "cameras.Camera",
        on_delete=models.CASCADE,
        related_name="sightings",
    )
    case = models.ForeignKey(
        "investigations.InvestigationCase",
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="sightings",
    )
    source_event = models.ForeignKey(
        "video_analytics.AnalyticsEvent",
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="sightings",
    )

    observed_at  = models.DateTimeField(db_index=True)
    description  = models.TextField(blank=True)
    detail       = models.JSONField(default=dict, blank=True)
    recorded_by  = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True, on_delete=models.SET_NULL,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("camera sighting")
        verbose_name_plural = _("camera sightings")
        ordering = ["-observed_at"]
        indexes = [
            models.Index(fields=["camera", "-observed_at"]),
            models.Index(fields=["case"]),
        ]

    def __str__(self) -> str:
        return f"Sighting at {self.camera.code} @ {self.observed_at:%Y-%m-%d %H:%M}"

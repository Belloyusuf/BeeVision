"""
BeeVision — Incidents models.

Five models:
  Incident            — the primary incident record
  IncidentCamera      — M2M: cameras linked to an incident
  IncidentRecording   — M2M: recordings attached to an incident
  IncidentNote        — append-only narrative notes
  IncidentActivityLog — append-only system/user activity trail

State machine:
  open → in_progress → resolved → closed
  any  → escalated   (from open or in_progress)
  escalated → in_progress (after escalation actioned)

Soft-delete: incidents are closed, never hard-deleted.
Audit: every state transition, assignment, and note is logged.
"""

import uuid

try:
    from django.contrib.gis.db import models as gis_models
    PointField = gis_models.PointField
except Exception:
    from django.db import models as gis_models  # type: ignore[assignment]
    class PointField(gis_models.TextField):  # type: ignore[misc]
        def __init__(self, *a, srid=4326, geography=False, **kw):
            super().__init__(*a, **kw)

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class IncidentCategory(models.TextChoices):
    INTRUSION         = "intrusion",         _("Intrusion")
    THEFT             = "theft",             _("Theft")
    VANDALISM         = "vandalism",         _("Vandalism")
    TRAFFIC           = "traffic",           _("Traffic Incident")
    PUBLIC_SAFETY     = "public_safety",     _("Public Safety")
    SUSPICIOUS        = "suspicious",        _("Suspicious Activity")
    TECHNICAL         = "technical",         _("Technical Fault")
    OTHER             = "other",             _("Other")


class IncidentSeverity(models.TextChoices):
    LOW      = "low",      _("Low")
    MEDIUM   = "medium",   _("Medium")
    HIGH     = "high",     _("High")
    CRITICAL = "critical", _("Critical")


class IncidentStatus(models.TextChoices):
    OPEN        = "open",        _("Open")
    IN_PROGRESS = "in_progress", _("In Progress")
    ESCALATED   = "escalated",   _("Escalated")
    RESOLVED    = "resolved",    _("Resolved")
    CLOSED      = "closed",      _("Closed")


# Valid state machine transitions
INCIDENT_TRANSITIONS: set[tuple[str, str]] = {
    (IncidentStatus.OPEN,        IncidentStatus.IN_PROGRESS),
    (IncidentStatus.OPEN,        IncidentStatus.ESCALATED),
    (IncidentStatus.IN_PROGRESS, IncidentStatus.ESCALATED),
    (IncidentStatus.IN_PROGRESS, IncidentStatus.RESOLVED),
    (IncidentStatus.ESCALATED,   IncidentStatus.IN_PROGRESS),
    (IncidentStatus.ESCALATED,   IncidentStatus.RESOLVED),
    (IncidentStatus.RESOLVED,    IncidentStatus.CLOSED),
    (IncidentStatus.RESOLVED,    IncidentStatus.IN_PROGRESS),  # re-open
}


class Incident(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    reference = models.CharField(
        max_length=30, unique=True,
        verbose_name=_("reference number"),
        help_text=_("Auto-generated. Format: INC-YYYY-NNNNN"),
    )

    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.PROTECT,
        related_name="incidents",
    )
    location = models.ForeignKey(
        "locations.Location",
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="incidents",
    )
    coordinates = PointField(
        null=True, blank=True, srid=4326,
        verbose_name=_("incident coordinates"),
    )

    category = models.CharField(max_length=20, choices=IncidentCategory.choices, db_index=True)
    severity = models.CharField(max_length=10, choices=IncidentSeverity.choices, db_index=True)
    title    = models.CharField(max_length=200)
    description = models.TextField()

    occurred_at = models.DateTimeField(
        verbose_name=_("when incident occurred"),
        help_text=_("Time the incident occurred (may differ from report time)."),
    )

    status      = models.CharField(max_length=15, choices=IncidentStatus.choices,
                                   default=IncidentStatus.OPEN, db_index=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_incidents",
    )
    created_by  = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_incidents",
    )

    # Resolution fields
    resolved_at         = models.DateTimeField(null=True, blank=True)
    resolution_summary  = models.TextField(blank=True)

    # Linked cameras and recordings (M2M via through models below)
    cameras    = models.ManyToManyField("cameras.Camera",    through="IncidentCamera",    blank=True)
    recordings = models.ManyToManyField("video_management.Recording", through="IncidentRecording", blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("incident")
        verbose_name_plural = _("incidents")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "-created_at"]),
            models.Index(fields=["organization", "-created_at"]),
            models.Index(fields=["category"]),
            models.Index(fields=["severity"]),
        ]

    def __str__(self) -> str:
        return f"{self.reference} — {self.title} [{self.status}]"

    @property
    def is_open(self) -> bool:
        return self.status not in (IncidentStatus.CLOSED,)

    def can_transition_to(self, new_status: str) -> bool:
        return (self.status, new_status) in INCIDENT_TRANSITIONS

    @classmethod
    def generate_reference(cls) -> str:
        year = timezone.now().year
        prefix = f"INC-{year}-"
        last = (
            cls.objects
            .filter(reference__startswith=prefix)
            .order_by("-reference")
            .values_list("reference", flat=True)
            .first()
        )
        if last:
            try:
                seq = int(last.split("-")[-1]) + 1
            except ValueError:
                seq = 1
        else:
            seq = 1
        return f"{prefix}{seq:05d}"


class IncidentCamera(models.Model):
    """Through model for Incident ↔ Camera M2M."""
    incident   = models.ForeignKey(Incident, on_delete=models.CASCADE)
    camera     = models.ForeignKey("cameras.Camera", on_delete=models.CASCADE)
    added_by   = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    added_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("incident", "camera")]


class IncidentRecording(models.Model):
    """Through model for Incident ↔ Recording M2M."""
    incident   = models.ForeignKey(Incident, on_delete=models.CASCADE)
    recording  = models.ForeignKey("video_management.Recording", on_delete=models.CASCADE)
    added_by   = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    added_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("incident", "recording")]


class IncidentNote(models.Model):
    """
    Append-only narrative note on an incident.
    Notes cannot be edited or deleted — corrections are new notes.
    """
    id         = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    incident   = models.ForeignKey(Incident, on_delete=models.CASCADE, related_name="notes")
    author     = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    body       = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def save(self, *args, **kwargs):
        if self.pk and IncidentNote.objects.filter(pk=self.pk).exists():
            raise RuntimeError("IncidentNote is append-only and cannot be modified.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("IncidentNote cannot be deleted.")


class IncidentActivityLog(models.Model):
    """
    Append-only system/user activity trail for an incident.
    One record per state change, assignment, or significant action.
    """
    id         = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    incident   = models.ForeignKey(Incident, on_delete=models.CASCADE, related_name="activity_log")
    actor      = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    action     = models.CharField(max_length=60)   # e.g. "status_changed", "assigned", "note_added"
    detail     = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def save(self, *args, **kwargs):
        if self.pk and IncidentActivityLog.objects.filter(pk=self.pk).exists():
            raise RuntimeError("IncidentActivityLog is append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("IncidentActivityLog cannot be deleted.")

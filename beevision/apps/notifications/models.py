"""
BeeVision — Notifications models.

NotificationRule  — configurable rule that maps event types to recipients
Notification      — a single delivered (or pending) notification

Event types that can trigger rules:
  camera_offline, gateway_disconnected, system_health,
  ai_event, incident_created, incident_updated, evidence_uploaded

Channels: in_app, email (SMS reserved for Stage 7 when provider is confirmed)
"""

import uuid

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class EventType(models.TextChoices):
    CAMERA_OFFLINE        = "camera_offline",        _("Camera Offline")
    GATEWAY_DISCONNECTED  = "gateway_disconnected",  _("Gateway Disconnected")
    SYSTEM_HEALTH         = "system_health",         _("System Health Warning")
    AI_EVENT              = "ai_event",              _("AI Analytics Event")
    INCIDENT_CREATED      = "incident_created",      _("Incident Created")
    INCIDENT_UPDATED      = "incident_updated",      _("Incident Updated")
    EVIDENCE_UPLOADED     = "evidence_uploaded",     _("Evidence Uploaded")


class Channel(models.TextChoices):
    IN_APP = "in_app", _("In-App")
    EMAIL  = "email",  _("Email")


class NotificationRule(models.Model):
    """
    Configurable rule: when event_type fires, notify role_targets via channels.
    Rules can be scoped to specific organizations.
    """
    id         = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name       = models.CharField(max_length=100, unique=True)
    event_type = models.CharField(max_length=30, choices=EventType.choices, db_index=True)

    # Additional filter conditions stored as JSON (e.g. severity threshold)
    condition  = models.JSONField(
        default=dict, blank=True,
        help_text=_("Optional filter conditions, e.g. {'severity': 'high'}."),
    )

    # Role names (from RBAC) that should receive this notification
    role_targets  = models.JSONField(
        default=list, blank=True,
        help_text=_("List of role names, e.g. ['Control Room Operator', 'Operations Supervisor']."),
    )
    # Specific org IDs to scope to (empty = all orgs)
    org_targets   = models.JSONField(
        default=list, blank=True,
        help_text=_("UUIDs of organizations to scope to. Empty = all organizations."),
    )

    channels   = models.JSONField(
        default=list,
        help_text=_("List of delivery channels, e.g. ['in_app', 'email']."),
    )
    is_active  = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("notification rule")
        ordering = ["event_type", "name"]

    def __str__(self) -> str:
        return f"{self.name} [{self.event_type}]"

    def matches_condition(self, event_data: dict) -> bool:
        """
        Check if the event data matches this rule's conditions.
        Simple key=value matching; extend for complex operators later.
        """
        for key, expected in self.condition.items():
            if event_data.get(key) != expected:
                return False
        return True


class Notification(models.Model):
    """A single notification instance delivered to a specific user."""
    id          = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    rule        = models.ForeignKey(
        NotificationRule, null=True, on_delete=models.SET_NULL, related_name="notifications"
    )
    recipient   = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    channel     = models.CharField(max_length=10, choices=Channel.choices)
    subject     = models.CharField(max_length=200)
    body        = models.TextField()
    event_type  = models.CharField(max_length=30, choices=EventType.choices, db_index=True)
    event_data  = models.JSONField(default=dict, blank=True)

    created_at   = models.DateTimeField(auto_now_add=True, db_index=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    read_at      = models.DateTimeField(null=True, blank=True)
    delivery_error = models.CharField(max_length=300, blank=True)

    class Meta:
        verbose_name = _("notification")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient", "-created_at"]),
            models.Index(fields=["recipient", "read_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.recipient.username}: {self.subject} [{self.channel}]"

    @property
    def is_read(self) -> bool:
        return self.read_at is not None

    @property
    def is_delivered(self) -> bool:
        return self.delivered_at is not None

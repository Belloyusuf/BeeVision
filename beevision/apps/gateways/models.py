"""
BeeVision — Gateway models.

A Gateway is a regional edge node that:
  - Aggregates local camera connections
  - Buffers data during central connectivity outages
  - Reports heartbeat and camera status to the central platform

Authentication: each gateway has a unique API token stored as a
bcrypt hash. The plaintext token is shown exactly once at provisioning
time and cannot be recovered — only rotated.

GatewaySyncEvent: queued events recorded by the gateway during outages,
replayed to central on reconnect.
"""

import hashlib
import os
import uuid

from django.contrib.auth import get_user_model
try:
    from django.contrib.gis.db import models as gis_models
    PointField = gis_models.PointField
except Exception:
    from django.db import models as gis_models  # type: ignore[assignment]
    class PointField(gis_models.TextField):  # type: ignore[misc]
        def __init__(self, *a, srid=4326, geography=False, **kw):
            super().__init__(*a, **kw)
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

User = get_user_model()


class GatewayStatus(models.TextChoices):
    PENDING      = "pending",      _("Pending")
    ACTIVE       = "active",       _("Active")
    DISCONNECTED = "disconnected", _("Disconnected")
    DISABLED     = "disabled",     _("Disabled")


class Gateway(models.Model):
    """
    Regional edge gateway node.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    name = models.CharField(max_length=200, verbose_name=_("name"))
    code = models.CharField(
        max_length=20,
        unique=True,
        verbose_name=_("code"),
        help_text=_("Short unique identifier, e.g. GW-ABJ-01."),
    )

    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.PROTECT,
        related_name="gateways",
        verbose_name=_("organization"),
    )
    location = models.ForeignKey(
        "locations.Location",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="gateways",
        verbose_name=_("location"),
    )
    coordinates = PointField(
        null=True,
        blank=True,
        srid=4326,
        verbose_name=_("coordinates"),
    )

    # Authentication — token hash only; plaintext never stored
    api_token_hash = models.CharField(
        max_length=128,
        verbose_name=_("API token hash"),
        help_text=_("SHA-256 hex digest of the gateway API token. Never store plaintext."),
    )

    status           = models.CharField(max_length=15, choices=GatewayStatus.choices, default=GatewayStatus.PENDING, db_index=True)
    last_heartbeat_at = models.DateTimeField(null=True, blank=True, verbose_name=_("last heartbeat"))
    firmware_version  = models.CharField(max_length=50, blank=True, verbose_name=_("firmware version"))
    config            = models.JSONField(
        default=dict,
        blank=True,
        verbose_name=_("configuration"),
        help_text=_("Bandwidth policy, buffer limits, forwarding rules."),
    )
    notes    = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    registered_by = models.ForeignKey(
        User,
        null=True,
        on_delete=models.SET_NULL,
        related_name="registered_gateways",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("gateway")
        verbose_name_plural = _("gateways")
        ordering = ["code"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["organization"]),
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"

    @property
    def is_connected(self) -> bool:
        return self.status == GatewayStatus.ACTIVE

    @property
    def seconds_since_heartbeat(self) -> float | None:
        if not self.last_heartbeat_at:
            return None
        return (timezone.now() - self.last_heartbeat_at).total_seconds()

    def verify_token(self, plaintext_token: str) -> bool:
        """Verify a plaintext token against the stored hash."""
        digest = hashlib.sha256(plaintext_token.encode()).hexdigest()
        return digest == self.api_token_hash

    @staticmethod
    def generate_token() -> tuple[str, str]:
        """
        Generate a new token.
        Returns (plaintext, hash) — store only the hash; show plaintext once.
        """
        plaintext = os.urandom(32).hex()  # 64-char hex string
        digest = hashlib.sha256(plaintext.encode()).hexdigest()
        return plaintext, digest


class GatewaySyncEvent(models.Model):
    """
    An event queued by a gateway during a connectivity outage.
    Replayed to central on reconnect; deleted after successful processing.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    gateway     = models.ForeignKey(Gateway, on_delete=models.CASCADE, related_name="sync_events")
    event_type  = models.CharField(max_length=50)
    payload     = models.JSONField(default=dict)
    occurred_at = models.DateTimeField()
    synced_at   = models.DateTimeField(null=True, blank=True)
    processed   = models.BooleanField(default=False, db_index=True)

    class Meta:
        verbose_name = _("gateway sync event")
        ordering = ["occurred_at"]
        indexes = [models.Index(fields=["gateway", "processed"])]

    def __str__(self) -> str:
        return f"{self.gateway.code}: {self.event_type} @ {self.occurred_at:%Y-%m-%d %H:%M}"

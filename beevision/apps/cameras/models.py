"""
BeeVision — Camera models.

Three models:
  Camera             — the primary registry entry
  CameraCredential   — encrypted credentials, separately permissioned
  CameraHealthCheck  — time-series health snapshots (pruned by retention job)

State machine (see SYSTEM_ARCHITECTURE.md §10):
  registered → discovered → authorization_pending → authorized
  authorized → connected (by stream service)
  connected  → offline   (by health monitor)
  offline    → connected (reconnect)
  any        → disabled  (manual)
  any        → unsupported (connector determination)

Credential encryption:
  Fernet symmetric encryption with key from CAMERA_CREDENTIAL_ENCRYPTION_KEY env var.
  The encrypted bytes are stored in CameraCredential.password_encrypted.
  Plaintext is NEVER stored, logged, or returned by any serializer.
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
from django.contrib.auth import get_user_model
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

User = get_user_model()


# ---------------------------------------------------------------------------
# Choices
# ---------------------------------------------------------------------------

class CameraStatus(models.TextChoices):
    REGISTERED            = "registered",             _("Registered")
    DISCOVERED            = "discovered",             _("Discovered")
    AUTHORIZATION_PENDING = "authorization_pending",  _("Authorization Pending")
    AUTHORIZED            = "authorized",             _("Authorized")
    CONNECTED             = "connected",              _("Connected")
    OFFLINE               = "offline",                _("Offline")
    UNSUPPORTED           = "unsupported",            _("Unsupported")
    DISABLED              = "disabled",               _("Disabled")


class CameraProtocol(models.TextChoices):
    ONVIF_T = "onvif_t", _("ONVIF Profile T")
    ONVIF_G = "onvif_g", _("ONVIF Profile G")
    RTSP    = "rtsp",    _("RTSP")
    MOCK    = "mock",    _("Mock (development only)")
    OTHER   = "other",   _("Other / Proprietary")


class HealthStatus(models.TextChoices):
    OK       = "ok",       _("OK")
    DEGRADED = "degraded", _("Degraded")
    OFFLINE  = "offline",  _("Offline")


# ---------------------------------------------------------------------------
# Camera
# ---------------------------------------------------------------------------

class Camera(models.Model):
    """
    Central registry entry for a CCTV camera or compatible device.

    A camera record is created before the device is reachable or authorized.
    The status field tracks where it is in the authorization and connection
    lifecycle — these are distinct states and must never be conflated.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    # --- Identity ---
    code = models.CharField(
        max_length=30,
        unique=True,
        verbose_name=_("camera code"),
        help_text=_("Human-readable unique identifier, e.g. ABJ-CENTRAL-0142."),
    )
    name         = models.CharField(max_length=200, verbose_name=_("name"))
    manufacturer = models.CharField(max_length=100, blank=True, verbose_name=_("manufacturer"))
    model        = models.CharField(max_length=100, blank=True, verbose_name=_("model"))
    serial_number = models.CharField(max_length=100, blank=True, verbose_name=_("serial number"))

    # --- Protocol ---
    primary_protocol = models.CharField(
        max_length=10,
        choices=CameraProtocol.choices,
        default=CameraProtocol.RTSP,
        verbose_name=_("primary protocol"),
    )
    # Additional supported protocols stored as a simple comma-separated string
    # (kept simple for pilot; JSONField can replace this if needed)
    additional_protocols = models.CharField(
        max_length=100,
        blank=True,
        verbose_name=_("additional protocols"),
        help_text=_("Comma-separated list of additional protocol codes."),
    )

    # --- Ownership and location ---
    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.PROTECT,
        related_name="cameras",
        verbose_name=_("organization"),
    )
    location = models.ForeignKey(
        "locations.Location",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="cameras",
        verbose_name=_("location"),
    )
    coordinates = PointField(
        null=True,
        blank=True,
        srid=4326,
        verbose_name=_("coordinates"),
        help_text=_("Precise camera position (WGS84 lon/lat)."),
    )
    gateway = models.ForeignKey(
        "gateways.Gateway",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="cameras",
        verbose_name=_("gateway"),
        help_text=_("Leave blank for direct central connection."),
    )

    # --- Status ---
    status = models.CharField(
        max_length=25,
        choices=CameraStatus.choices,
        default=CameraStatus.REGISTERED,
        db_index=True,
        verbose_name=_("status"),
    )

    # --- Authorization ---
    authorized_at           = models.DateTimeField(null=True, blank=True)
    authorized_by           = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="authorized_cameras",
        verbose_name=_("authorized by"),
    )
    authorization_reference = models.CharField(
        max_length=100,
        blank=True,
        verbose_name=_("authorization reference"),
        help_text=_("Document or permit reference for the authorization decision."),
    )

    # --- Technical ---
    recording_capable   = models.BooleanField(default=False, verbose_name=_("recording capable"))
    install_date        = models.DateField(null=True, blank=True, verbose_name=_("install date"))
    last_successful_connection = models.DateTimeField(
        null=True, blank=True,
        verbose_name=_("last successful connection"),
    )
    notes = models.TextField(blank=True, verbose_name=_("notes"))

    is_active  = models.BooleanField(default=True, verbose_name=_("active"))
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("camera")
        verbose_name_plural = _("cameras")
        ordering = ["code"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["organization"]),
            models.Index(fields=["gateway"]),
            models.Index(fields=["location"]),
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"

    # --- State machine transition guards ---

    @property
    def can_be_authorized(self) -> bool:
        return self.status in (
            CameraStatus.REGISTERED,
            CameraStatus.DISCOVERED,
            CameraStatus.AUTHORIZATION_PENDING,
        )

    @property
    def is_accessible(self) -> bool:
        """True when stream sessions and analytics can be assigned."""
        return self.status in (CameraStatus.AUTHORIZED, CameraStatus.CONNECTED)

    @property
    def is_online(self) -> bool:
        return self.status == CameraStatus.CONNECTED


# ---------------------------------------------------------------------------
# Camera Credentials — separate model for restricted access
# ---------------------------------------------------------------------------

class CameraCredential(models.Model):
    """
    Encrypted credentials for a camera.

    Access to this model requires the 'view_camera_credentials' permission.
    The password is stored as Fernet-encrypted bytes and is NEVER returned
    in plaintext through any API, template, or log.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    camera = models.OneToOneField(
        Camera,
        on_delete=models.CASCADE,
        related_name="credential",
        verbose_name=_("camera"),
    )

    username          = models.CharField(max_length=100, blank=True, verbose_name=_("username"))
    password_encrypted = models.BinaryField(verbose_name=_("encrypted password"))
    rtsp_url          = models.TextField(
        blank=True,
        verbose_name=_("RTSP URL"),
        help_text=_("Full RTSP URL including stream path (no credentials in URL)."),
    )
    onvif_device_url  = models.TextField(
        blank=True,
        verbose_name=_("ONVIF device service URL"),
    )
    http_port         = models.PositiveIntegerField(default=80, verbose_name=_("HTTP port"))

    updated_by  = models.ForeignKey(
        User,
        null=True,
        on_delete=models.SET_NULL,
        related_name="updated_credentials",
    )
    updated_at  = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("camera credential")

    def __str__(self) -> str:
        return f"Credentials for {self.camera.code}"

    def set_password(self, plaintext: str) -> None:
        """
        Encrypt and store a plaintext password.
        Raises ValueError if CAMERA_CREDENTIAL_ENCRYPTION_KEY is not configured.
        """
        from cryptography.fernet import Fernet, InvalidToken
        key = settings.CAMERA_CREDENTIAL_ENCRYPTION_KEY
        if not key:
            raise ValueError(
                "CAMERA_CREDENTIAL_ENCRYPTION_KEY is not configured. "
                "Cannot store camera credentials."
            )
        f = Fernet(key.encode() if isinstance(key, str) else key)
        self.password_encrypted = f.encrypt(plaintext.encode())

    def get_password(self) -> str:
        """
        Decrypt and return the plaintext password.
        Raises ValueError if decryption fails.
        Call site must hold 'view_camera_credentials' permission.
        """
        from cryptography.fernet import Fernet, InvalidToken
        key = settings.CAMERA_CREDENTIAL_ENCRYPTION_KEY
        if not key:
            raise ValueError("CAMERA_CREDENTIAL_ENCRYPTION_KEY is not configured.")
        f = Fernet(key.encode() if isinstance(key, str) else key)
        try:
            return f.decrypt(bytes(self.password_encrypted)).decode()
        except InvalidToken as exc:
            raise ValueError("Failed to decrypt camera credential.") from exc


# ---------------------------------------------------------------------------
# Camera Health Check — time-series snapshots
# ---------------------------------------------------------------------------

class CameraHealthCheck(models.Model):
    """
    Point-in-time health snapshot written by the stream health monitor.
    Records are retained for a configurable period (default 90 days)
    and pruned by a Celery beat task.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    camera     = models.ForeignKey(Camera, on_delete=models.CASCADE, related_name="health_checks")
    checked_at = models.DateTimeField(default=timezone.now, db_index=True)

    is_reachable      = models.BooleanField()
    stream_resolution = models.CharField(max_length=20, blank=True)
    fps_reported      = models.PositiveSmallIntegerField(null=True, blank=True)
    packet_loss_pct   = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    status            = models.CharField(max_length=10, choices=HealthStatus.choices)
    detail            = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name = _("camera health check")
        ordering = ["-checked_at"]
        indexes = [
            models.Index(fields=["camera", "-checked_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.camera.code} @ {self.checked_at:%Y-%m-%d %H:%M} — {self.status}"

"""
BeeVision — Video analytics models.

Three models:
  AnalyticsModel         — registry entry for a versioned ML model
  AnalyticsConfiguration — per-camera assignment of a model with parameters
  AnalyticsEvent         — a single detection event from an active configuration

Design rules:
  - Every event carries its model ID, version, and config at the time of
    production. Changing a model deployment never alters historical events.
  - All events are PENDING until a human operator reviews them.
  - No automated action is ever taken from an event alone.
  - Confidence scores are stored but never used to automatically escalate.
  - No biometric model types are defined in this module.
"""

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


# ---------------------------------------------------------------------------
# Choices
# ---------------------------------------------------------------------------

class TaskType(models.TextChoices):
    MOTION           = "motion",           _("Motion Detection")
    PERSON           = "person",           _("Person Detection")
    VEHICLE          = "vehicle",          _("Vehicle Detection")
    VEHICLE_CLASS    = "vehicle_class",    _("Vehicle Classification")
    INTRUSION        = "intrusion",        _("Restricted Area Intrusion")
    LINE_CROSSING    = "line_crossing",    _("Line Crossing")
    CROWD_DENSITY    = "crowd_density",    _("Crowd Density Estimation")
    TAMPERING        = "tampering",        _("Camera Tampering Detection")
    SCENE_CHANGE     = "scene_change",     _("Scene Change Detection")
    OBJECT           = "object",           _("Object Detection (General)")


class DeploymentStatus(models.TextChoices):
    REGISTERED = "registered", _("Registered")
    STAGING    = "staging",    _("Staging")
    PRODUCTION = "production", _("Production")
    RETIRED    = "retired",    _("Retired")


class ReviewStatus(models.TextChoices):
    PENDING   = "pending",   _("Pending Review")
    CONFIRMED = "confirmed", _("Confirmed")
    DISMISSED = "dismissed", _("Dismissed")
    ESCALATED = "escalated", _("Escalated to Incident")


# ---------------------------------------------------------------------------
# Analytics Model Registry
# ---------------------------------------------------------------------------

class AnalyticsModel(models.Model):
    """
    Registry entry for a versioned ML model artifact.

    Each distinct (identifier, version) pair is a separate record.
    Models are never deleted — they are retired so historical events
    still reference a valid model record.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    identifier = models.CharField(
        max_length=100,
        verbose_name=_("model identifier"),
        help_text=_("Slug-style identifier, e.g. yolov8-person-detect."),
    )
    version = models.CharField(
        max_length=20,
        verbose_name=_("version"),
        help_text=_("Semantic version, e.g. 1.2.0."),
    )
    task_type = models.CharField(
        max_length=15,
        choices=TaskType.choices,
        verbose_name=_("task type"),
    )
    description = models.TextField(blank=True)

    # Configuration schema — JSON Schema describing valid params for this model
    config_schema = models.JSONField(
        default=dict,
        blank=True,
        verbose_name=_("configuration schema"),
    )
    # Evaluation metrics from validation testing
    evaluation_metrics = models.JSONField(
        default=dict,
        blank=True,
        verbose_name=_("evaluation metrics"),
        help_text=_(
            "Precision, recall, mAP, etc. from validated testing. "
            "Do not claim accuracy without real measurements."
        ),
    )
    # Where the model weights live (S3 key, path, etc.)
    artifact_uri = models.TextField(
        blank=True,
        verbose_name=_("artifact URI"),
    )

    deployment_status = models.CharField(
        max_length=15,
        choices=DeploymentStatus.choices,
        default=DeploymentStatus.REGISTERED,
        db_index=True,
    )
    # GPU required?
    requires_gpu = models.BooleanField(default=False)
    # Inference fps on reference hardware
    reference_fps = models.FloatField(
        null=True, blank=True,
        verbose_name=_("reference inference FPS"),
        help_text=_("Measured on reference hardware. State the hardware in description."),
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("analytics model")
        verbose_name_plural = _("analytics models")
        unique_together = [("identifier", "version")]
        ordering = ["identifier", "version"]

    def __str__(self) -> str:
        return f"{self.identifier} v{self.version} [{self.task_type}] — {self.deployment_status}"

    @property
    def is_deployable(self) -> bool:
        return self.deployment_status in (
            DeploymentStatus.STAGING, DeploymentStatus.PRODUCTION
        )


# ---------------------------------------------------------------------------
# Analytics Configuration (per-camera assignment)
# ---------------------------------------------------------------------------

class AnalyticsConfiguration(models.Model):
    """
    Assignment of an analytics model to a camera with specific parameters.

    One camera can have multiple active configurations (e.g. motion detection
    AND person detection running simultaneously). Each is managed independently.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    model = models.ForeignKey(
        AnalyticsModel,
        on_delete=models.PROTECT,
        related_name="configurations",
        verbose_name=_("analytics model"),
    )
    camera = models.ForeignKey(
        "cameras.Camera",
        on_delete=models.CASCADE,
        related_name="analytics_configurations",
        verbose_name=_("camera"),
    )

    # Model-specific parameters: zones, lines, thresholds, etc.
    params = models.JSONField(
        default=dict,
        blank=True,
        verbose_name=_("parameters"),
        help_text=_(
            "Model-specific configuration. Must conform to the model's config_schema."
        ),
    )

    # Minimum confidence to generate an event (0.0 – 1.0)
    confidence_threshold = models.DecimalField(
        max_digits=4,
        decimal_places=3,
        default="0.600",
        verbose_name=_("confidence threshold"),
    )

    is_active = models.BooleanField(default=True, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.SET_NULL,
        related_name="created_analytics_configs",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("analytics configuration")
        verbose_name_plural = _("analytics configurations")
        ordering = ["camera", "model"]
        indexes = [
            models.Index(fields=["camera", "is_active"]),
        ]

    def __str__(self) -> str:
        return f"{self.camera.code} ← {self.model.identifier} v{self.model.version}"


# ---------------------------------------------------------------------------
# Analytics Event
# ---------------------------------------------------------------------------

class AnalyticsEvent(models.Model):
    """
    A single detection event produced by an analytics configuration.

    Immutable after creation — the review fields (review_status,
    reviewed_by, reviewed_at) are the only mutable columns.

    Every event MUST be reviewed by a human before any action is taken.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    camera = models.ForeignKey(
        "cameras.Camera",
        on_delete=models.PROTECT,
        related_name="analytics_events",
        verbose_name=_("camera"),
    )
    configuration = models.ForeignKey(
        AnalyticsConfiguration,
        on_delete=models.SET_NULL,
        null=True,
        related_name="events",
        verbose_name=_("configuration"),
        help_text=_("The active configuration that produced this event."),
    )

    # Denormalized model info preserved even if configuration changes
    model_identifier = models.CharField(max_length=100)
    model_version    = models.CharField(max_length=20)
    task_type        = models.CharField(max_length=15, choices=TaskType.choices, db_index=True)
    confidence       = models.DecimalField(max_digits=5, decimal_places=4)
    occurred_at      = models.DateTimeField(db_index=True)

    # Detection payload — bounding boxes, zone IDs, counts, etc.
    # Never contains personal identity information.
    payload = models.JSONField(
        default=dict,
        blank=True,
        help_text=_(
            "Bounding boxes, zone triggers, density counts, etc. "
            "Must not contain personal identity data."
        ),
    )

    # Reference to keyframe stored in object storage
    frame_ref = models.CharField(
        max_length=500,
        blank=True,
        verbose_name=_("frame reference"),
        help_text=_("S3 key for the keyframe associated with this event."),
    )

    # Review fields — set by operator, immutable after review
    review_status = models.CharField(
        max_length=10,
        choices=ReviewStatus.choices,
        default=ReviewStatus.PENDING,
        db_index=True,
    )
    reviewed_by  = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_analytics_events",
    )
    reviewed_at  = models.DateTimeField(null=True, blank=True)
    review_note  = models.TextField(blank=True)

    # If escalated: linked incident
    incident = models.ForeignKey(
        "incidents.Incident",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="analytics_events",
        verbose_name=_("linked incident"),
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("analytics event")
        verbose_name_plural = _("analytics events")
        ordering = ["-occurred_at"]
        indexes = [
            models.Index(fields=["camera", "-occurred_at"]),
            models.Index(fields=["review_status", "-occurred_at"]),
            models.Index(fields=["task_type", "-occurred_at"]),
            # Partial index on pending — the most common query
            models.Index(
                fields=["review_status"],
                name="ae_pending_idx",
                condition=models.Q(review_status="pending"),
            ),
        ]

    def __str__(self) -> str:
        return (
            f"{self.camera.code} | {self.task_type} | "
            f"{self.confidence:.2%} | {self.review_status} "
            f"@ {self.occurred_at:%Y-%m-%d %H:%M}"
        )

    def is_reviewed(self) -> bool:
        return self.review_status != ReviewStatus.PENDING

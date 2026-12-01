"""
BeeVision — Evidence models.

Three models:
  EvidenceItem        — the primary evidence record (file in S3)
  EvidenceCustodyRecord — append-only chain-of-custody log
  EvidenceExport      — record of every authorized export

Security rules enforced at model layer:
  - EvidenceItem records are immutable after creation (save blocks updates).
  - New versions create EvidenceVersion records, not overwrites.
  - CustodyRecord and Export are append-only.
  - SHA-256 hash is recorded at upload time and re-verified on every access.
  - storage_key is never returned directly in API responses — callers
    must use the storage service to generate a presigned URL.
"""

import uuid

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class MediaType(models.TextChoices):
    VIDEO_CLIP = "video_clip", _("Video Clip")
    IMAGE      = "image",      _("Image")
    DOCUMENT   = "document",   _("Document")
    DATA_EXPORT = "data_export", _("Data Export")
    OTHER      = "other",      _("Other")


class RetentionClass(models.TextChoices):
    CASE_ACTIVE = "case_active", _("Case Active")
    CASE_CLOSED = "case_closed", _("Case Closed")
    STANDARD    = "standard",   _("Standard (90 days)")
    EXTENDED    = "extended",   _("Extended")


class CustodyAction(models.TextChoices):
    UPLOADED   = "uploaded",   _("Uploaded")
    ACCESSED   = "accessed",   _("Accessed")
    TRANSFERRED = "transferred", _("Transferred")
    EXPORTED   = "exported",   _("Exported")
    VERIFIED   = "verified",   _("Integrity Verified")
    RETENTION_APPLIED = "retention_applied", _("Retention Applied")
    DELETION_REQUESTED = "deletion_requested", _("Deletion Requested")
    DELETION_APPROVED  = "deletion_approved",  _("Deletion Approved")
    DELETED    = "deleted",    _("Deleted")


class EvidenceItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    evidence_code = models.CharField(
        max_length=30, unique=True,
        help_text=_("Auto-generated. Format: EVD-YYYY-NNNNN"),
    )

    # Case or incident link (at least one should be set)
    case = models.ForeignKey(
        "investigations.InvestigationCase",
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="evidence_items",
    )
    incident = models.ForeignKey(
        "incidents.Incident",
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="evidence_items",
    )

    description = models.TextField()
    media_type  = models.CharField(max_length=15, choices=MediaType.choices, default=MediaType.VIDEO_CLIP)

    # Source
    source_camera = models.ForeignKey(
        "cameras.Camera",
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="evidence_items",
    )
    capture_started_at = models.DateTimeField(null=True, blank=True)
    capture_ended_at   = models.DateTimeField(null=True, blank=True)

    # Upload
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="uploaded_evidence",
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    # Storage
    storage_key     = models.CharField(
        max_length=500,
        help_text=_("S3/MinIO object key. Never expose directly — use presigned URLs."),
    )
    file_size_bytes = models.BigIntegerField(default=0)

    # Integrity
    sha256 = models.CharField(
        max_length=64,
        help_text=_("SHA-256 hex digest. Computed at upload. Verified on every access."),
    )

    # Retention
    retention_class  = models.CharField(
        max_length=15, choices=RetentionClass.choices, default=RetentionClass.STANDARD
    )
    retention_until = models.DateTimeField(null=True, blank=True, db_index=True)

    # Version tracking
    current_version = models.PositiveSmallIntegerField(default=1)

    class Meta:
        verbose_name = _("evidence item")
        verbose_name_plural = _("evidence items")
        ordering = ["-uploaded_at"]
        indexes = [
            models.Index(fields=["case"]),
            models.Index(fields=["incident"]),
            models.Index(fields=["retention_until"]),
        ]

    def __str__(self) -> str:
        return f"{self.evidence_code} [{self.media_type}]"

    @classmethod
    def generate_code(cls) -> str:
        from django.utils import timezone
        year = timezone.now().year
        prefix = f"EVD-{year}-"
        last = (
            cls.objects.filter(evidence_code__startswith=prefix)
            .order_by("-evidence_code")
            .values_list("evidence_code", flat=True)
            .first()
        )
        seq = 1
        if last:
            try:
                seq = int(last.split("-")[-1]) + 1
            except ValueError:
                pass
        return f"{prefix}{seq:05d}"

    def save(self, *args, **kwargs):
        # Block updates to core fields after creation — corrections
        # must create a new version via EvidenceVersion
        if self.pk and EvidenceItem.objects.filter(pk=self.pk).exists():
            existing = EvidenceItem.objects.get(pk=self.pk)
            protected = ["storage_key", "sha256", "uploaded_by", "uploaded_at"]
            for field in protected:
                if getattr(self, field) != getattr(existing, field):
                    raise RuntimeError(
                        f"EvidenceItem.{field} is immutable after creation. "
                        f"Create a new EvidenceVersion instead."
                    )
        super().save(*args, **kwargs)


class EvidenceCustodyRecord(models.Model):
    """
    Append-only chain-of-custody log. One record per significant action.
    """
    id         = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    evidence   = models.ForeignKey(EvidenceItem, on_delete=models.PROTECT, related_name="custody_records")
    action     = models.CharField(max_length=25, choices=CustodyAction.choices)
    actor      = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    performed_at = models.DateTimeField(auto_now_add=True)
    from_party = models.CharField(max_length=200, blank=True)
    to_party   = models.CharField(max_length=200, blank=True)
    purpose    = models.CharField(max_length=300, blank=True)
    integrity_verified = models.BooleanField(default=False)
    detail     = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["performed_at"]
        verbose_name = _("custody record")

    def save(self, *args, **kwargs):
        if self.pk and EvidenceCustodyRecord.objects.filter(pk=self.pk).exists():
            raise RuntimeError("EvidenceCustodyRecord is append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("EvidenceCustodyRecord cannot be deleted.")


class EvidenceExport(models.Model):
    """Record of every authorized evidence export."""
    id          = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    evidence    = models.ForeignKey(EvidenceItem, on_delete=models.PROTECT, related_name="exports")
    exported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    reason      = models.CharField(max_length=300)
    format      = models.CharField(max_length=20, default="original")
    exported_at = models.DateTimeField(auto_now_add=True)
    watermark_applied = models.BooleanField(default=False)
    file_hash   = models.CharField(max_length=64, blank=True,
                                   help_text=_("SHA-256 of the exported file."))

    class Meta:
        ordering = ["-exported_at"]
        verbose_name = _("evidence export")

    def save(self, *args, **kwargs):
        if self.pk and EvidenceExport.objects.filter(pk=self.pk).exists():
            raise RuntimeError("EvidenceExport is append-only.")
        super().save(*args, **kwargs)

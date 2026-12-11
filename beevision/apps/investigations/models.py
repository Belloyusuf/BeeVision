"""
BeeVision — Investigation case models.

Five models:
  InvestigationCase    — the case record with camera scope + time windows
  CaseCamera           — which cameras an investigator may search within this case
  CaseTimeWindow       — the authorized time range per camera
  CaseInvestigator     — investigators assigned to the case
  CaseNote             — append-only case notes
  CaseApproval         — review/approval decisions for case closure

Security rules:
  - Investigators can only access cameras listed in their case's CaseCamera scope.
  - Footage retrieval is scoped to CaseTimeWindow per camera — not the entire history.
  - Case closure requires at least one approval from an Operations Supervisor or above.
  - Notes and approvals are append-only.
"""

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class CaseStatus(models.TextChoices):
    OPEN         = "open",         _("Open")
    UNDER_REVIEW = "under_review", _("Under Review")
    CLOSED       = "closed",       _("Closed")
    ARCHIVED     = "archived",     _("Archived")


class ApprovalDecision(models.TextChoices):
    APPROVED           = "approved",           _("Approved")
    REJECTED           = "rejected",           _("Rejected")
    CHANGES_REQUESTED  = "changes_requested",  _("Changes Requested")


class InvestigationCase(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    reference = models.CharField(
        max_length=30, unique=True,
        help_text=_("Auto-generated. Format: CASE-YYYY-NNNNN"),
    )
    title    = models.CharField(max_length=200)
    summary  = models.TextField(blank=True)

    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.PROTECT,
        related_name="cases",
    )
    incident = models.ForeignKey(
        "incidents.Incident",
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="cases",
        help_text=_("Originating incident, if any."),
    )

    lead_investigator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="led_cases",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_cases",
    )

    status    = models.CharField(max_length=15, choices=CaseStatus.choices,
                                 default=CaseStatus.OPEN, db_index=True)
    opened_at = models.DateTimeField(default=timezone.now)
    closed_at = models.DateTimeField(null=True, blank=True)

    # M2M through models below
    cameras      = models.ManyToManyField("cameras.Camera", through="CaseCamera", blank=True)
    investigators = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through="CaseInvestigator",
        through_fields=("case", "investigator"),
        related_name="investigation_cases",
        blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("investigation case")
        verbose_name_plural = _("investigation cases")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "-created_at"]),
            models.Index(fields=["organization"]),
        ]

    def __str__(self) -> str:
        return f"{self.reference} — {self.title} [{self.status}]"

    @classmethod
    def generate_reference(cls) -> str:
        year = timezone.now().year
        prefix = f"CASE-{year}-"
        last = (
            cls.objects.filter(reference__startswith=prefix)
            .order_by("-reference")
            .values_list("reference", flat=True)
            .first()
        )
        seq = 1
        if last:
            try:
                seq = int(last.split("-")[-1]) + 1
            except ValueError:
                pass
        return f"{prefix}{seq:05d}"


class CaseCamera(models.Model):
    """
    Links a camera to a case and defines the authorized time window.
    Investigators may ONLY access footage within this window.
    """
    case       = models.ForeignKey(InvestigationCase, on_delete=models.CASCADE, related_name="case_cameras")
    camera     = models.ForeignKey("cameras.Camera", on_delete=models.CASCADE)
    start_time = models.DateTimeField(verbose_name=_("window start"))
    end_time   = models.DateTimeField(verbose_name=_("window end"))
    added_by   = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    added_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("case", "camera")]
        verbose_name = _("case camera")

    def __str__(self) -> str:
        return f"{self.case.reference} ← {self.camera.code} [{self.start_time:%Y-%m-%d} → {self.end_time:%Y-%m-%d}]"

    def contains_timestamp(self, ts) -> bool:
        """Return True if ts falls within this window."""
        return self.start_time <= ts <= self.end_time


class CaseInvestigator(models.Model):
    case       = models.ForeignKey(InvestigationCase, on_delete=models.CASCADE)
    investigator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    added_by   = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
        related_name="added_investigators",
    )
    added_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("case", "investigator")]


class CaseNote(models.Model):
    """Append-only case note."""
    id         = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case       = models.ForeignKey(InvestigationCase, on_delete=models.CASCADE, related_name="notes")
    author     = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    body       = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def save(self, *args, **kwargs):
        if self.pk and CaseNote.objects.filter(pk=self.pk).exists():
            raise RuntimeError("CaseNote is append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("CaseNote cannot be deleted.")


class CaseApproval(models.Model):
    """Approval/rejection record for case closure."""
    id         = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case       = models.ForeignKey(InvestigationCase, on_delete=models.CASCADE, related_name="approvals")
    approver   = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    decision   = models.CharField(max_length=20, choices=ApprovalDecision.choices)
    note       = models.TextField(blank=True)
    decided_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-decided_at"]

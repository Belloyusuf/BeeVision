"""
BeeVision — Audit Log model.

AuditRecord is append-only. The application DB role has UPDATE and
DELETE revoked on this table (enforced in migration 0002_protect_audit_table).

Records are immutable once written. No UPDATE or DELETE API exists.
The Django admin shows audit records as read-only.

Sensitive field values (passwords, tokens, encrypted blobs) are NEVER
included in audit record detail — only object identifiers and action metadata.
"""

import uuid

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class AuditRecord(models.Model):
    """
    An immutable record of a sensitive platform operation.

    Written by the audit_log() service function. Never modified after creation.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    occurred_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        verbose_name=_("occurred at"),
        help_text=_("Server-generated UTC timestamp. Cannot be set by the caller."),
    )

    # Actor — null for system-generated events
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_records",
        verbose_name=_("actor"),
        help_text=_("The user who performed the action, or null for system events."),
    )
    actor_username = models.CharField(
        max_length=150,
        blank=True,
        verbose_name=_("actor username"),
        help_text=_("Denormalized username preserved even if the user account is deleted."),
    )
    actor_ip = models.GenericIPAddressField(
        null=True,
        blank=True,
        verbose_name=_("actor IP"),
    )

    # Action — what happened
    action = models.CharField(
        max_length=60,
        db_index=True,
        verbose_name=_("action"),
        help_text=_("Action codename, e.g. login_success, stream_access, evidence_export."),
    )

    # Object — what was acted on
    object_type = models.CharField(
        max_length=60,
        blank=True,
        db_index=True,
        verbose_name=_("object type"),
        help_text=_("Model name, e.g. camera, evidence, user."),
    )
    object_id = models.UUIDField(
        null=True,
        blank=True,
        db_index=True,
        verbose_name=_("object ID"),
    )
    object_repr = models.CharField(
        max_length=200,
        blank=True,
        verbose_name=_("object representation"),
        help_text=_("Human-readable identifier, e.g. camera code or username."),
    )

    # Additional context — no sensitive values
    detail = models.JSONField(
        default=dict,
        blank=True,
        verbose_name=_("detail"),
        help_text=_(
            "Additional context. Must not contain passwords, tokens, "
            "encrypted data, or personal information beyond what is needed "
            "for accountability."
        ),
    )

    # Request correlation
    request_id = models.CharField(
        max_length=40,
        blank=True,
        db_index=True,
        verbose_name=_("request ID"),
        help_text=_("Correlates all audit records from the same HTTP request."),
    )

    class Meta:
        verbose_name = _("audit record")
        verbose_name_plural = _("audit records")
        ordering = ["-occurred_at"]
        indexes = [
            models.Index(fields=["action"]),
            models.Index(fields=["actor"]),
            models.Index(fields=["object_type", "object_id"]),
            models.Index(fields=["-occurred_at", "action"]),
        ]
        # Application-level: no update/delete methods exposed.
        # DB-level protection applied in migration 0002.

    def __str__(self) -> str:
        actor = self.actor_username or "system"
        return f"[{self.occurred_at:%Y-%m-%d %H:%M:%S}] {actor} — {self.action}"

    # Explicitly block save() from updating an existing record
    def save(self, *args, **kwargs):
        if self.pk and AuditRecord.objects.filter(pk=self.pk).exists():
            raise RuntimeError(
                "AuditRecord is immutable. Use AuditRecord.objects.create() only."
            )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError(
            "AuditRecord cannot be deleted through the application layer."
        )

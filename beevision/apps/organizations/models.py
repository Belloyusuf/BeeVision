"""
BeeVision — Organizations model.

Hierarchy: national → regional → state_command → unit
(4 levels by default; adjustable via OrgType choices without a schema change)

Design decisions:
  - Self-referencing FK (parent_id) with MPTT-style ancestor queries via
    path traversal rather than a full MPTT library. For the pilot scale
    (dozens of orgs, not thousands) simple parent traversal is sufficient.
    If the tree grows large, django-treebeard can be added later.
  - `code` is a short unique identifier used in camera codes and reports.
  - Soft-delete via `is_active`; deactivating an org does not cascade to
    children automatically — that requires an explicit admin action so
    no accidental mass-deactivation occurs.
"""

import uuid

from django.db import models
from django.utils.translation import gettext_lazy as _


class OrgType(models.TextChoices):
    NATIONAL      = "national",       _("National")
    REGIONAL      = "regional",       _("Regional")
    STATE_COMMAND = "state_command",  _("State Command")
    UNIT          = "unit",           _("Unit")


class Organization(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,   # prevent accidental orphaning
        related_name="children",
        verbose_name=_("parent organization"),
        help_text=_("Leave blank for the top-level (national) organization."),
    )
    name = models.CharField(max_length=200, verbose_name=_("name"))
    code = models.CharField(
        max_length=20,
        unique=True,
        verbose_name=_("code"),
        help_text=_("Short unique identifier, e.g. DSS-NATIONAL, DSS-NW-ZONE."),
    )
    org_type = models.CharField(
        max_length=20,
        choices=OrgType.choices,
        verbose_name=_("organization type"),
    )
    description = models.TextField(blank=True, verbose_name=_("description"))
    is_active = models.BooleanField(default=True, verbose_name=_("active"))

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("organization")
        verbose_name_plural = _("organizations")
        ordering = ["org_type", "name"]
        indexes = [
            models.Index(fields=["org_type"]),
            models.Index(fields=["parent"]),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"

    def get_ancestors(self) -> list["Organization"]:
        """
        Return the chain of ancestor organizations from root to parent.
        Performs one DB query per level — acceptable for a shallow tree.
        """
        ancestors = []
        current = self.parent
        seen: set[uuid.UUID] = set()
        while current is not None:
            if current.pk in seen:
                break  # guard against accidental circular references
            seen.add(current.pk)
            ancestors.insert(0, current)
            current = current.parent
        return ancestors

    def get_descendants(self) -> models.QuerySet:
        """
        Return all direct children. For deep traversal use recursive
        get_all_descendants() — not needed at pilot scale.
        """
        return Organization.objects.filter(parent=self, is_active=True)

    def get_all_descendants_ids(self) -> set[uuid.UUID]:
        """
        Return the IDs of all descendant orgs (recursive BFS).
        Used for org-scoped query filters.
        """
        result: set[uuid.UUID] = set()
        queue = [self.pk]
        while queue:
            current_id = queue.pop()
            children = Organization.objects.filter(
                parent_id=current_id, is_active=True
            ).values_list("pk", flat=True)
            for child_id in children:
                if child_id not in result:
                    result.add(child_id)
                    queue.append(child_id)
        return result

"""
BeeVision — Organization service layer.

Provides org-scoping helpers used across the platform.
"""

import uuid
from typing import Optional

from django.contrib.auth import get_user_model
from django.db.models import QuerySet

from .models import Organization

User = get_user_model()


def get_user_org(user) -> Optional[Organization]:
    """Return the user's Organization, or None if not assigned."""
    if not hasattr(user, "organization") or user.organization is None:
        return None
    try:
        if isinstance(user.organization, Organization):
            return user.organization if user.organization.is_active else None
        return Organization.objects.get(pk=user.organization_id, is_active=True)
    except Organization.DoesNotExist:
        return None


def get_accessible_org_ids(user) -> set[uuid.UUID]:
    """
    Return the set of organization IDs the user can access.

    Rules:
      - Superusers and System/Security Administrators see all orgs.
      - Other users see their own org and all its descendants.
      - Users with no org assigned see nothing beyond their own record.
    """
    if user.is_superuser:
        return set(Organization.objects.filter(is_active=True).values_list("pk", flat=True))

    admin_roles = {"System Administrator", "Security Administrator"}
    user_roles = set(user.groups.values_list("name", flat=True))
    if user_roles & admin_roles:
        return set(Organization.objects.filter(is_active=True).values_list("pk", flat=True))

    org = get_user_org(user)
    if not org:
        return set()

    descendants = org.get_all_descendants_ids()
    return {org.pk} | descendants


def filter_by_org_scope(queryset: QuerySet, user, org_field: str = "organization") -> QuerySet:
    """
    Filter a queryset to only include records accessible to the user's org scope.

    Usage:
        cameras = filter_by_org_scope(Camera.objects.all(), request.user)
    """
    accessible = get_accessible_org_ids(user)
    return queryset.filter(**{f"{org_field}__in": accessible})

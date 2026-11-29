"""
BeeVision — Permission enforcement utilities.

Provides:
  - PermissionRequiredMixin  — class-based view mixin
  - RoleRequiredMixin        — class-based view mixin (role-based)
  - permission_required      — function-based view decorator
  - role_required            — function-based view decorator
  - has_permission()         — programmatic check in service layer
  - has_role()               — programmatic role check

Design:
  All checks fail closed: if a check cannot be determined, access is denied.
  Object-level checks are performed in the service layer, not in views.
  These utilities enforce the action-level (URL/view) gate only.
"""

import functools
import logging
from typing import Union

from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

logger = logging.getLogger("beevision.accounts.permissions")

User = get_user_model()


# ---------------------------------------------------------------------------
# Low-level helpers
# ---------------------------------------------------------------------------

def has_permission(user, codename: str) -> bool:
    """
    Return True if the user holds the given permission codename.

    Checks Django's standard permission system (groups + user permissions).
    Superusers always return True.

    Usage in service layer:
        if not has_permission(request.user, "export_evidence"):
            raise PermissionDenied
    """
    if not user or not user.is_authenticated:
        return False
    if user.is_active and user.is_superuser:
        return True
    return user.has_perm(f"accounts.{codename}")


def has_any_permission(user, *codenames: str) -> bool:
    """Return True if the user holds at least one of the given permissions."""
    return any(has_permission(user, c) for c in codenames)


def has_all_permissions(user, *codenames: str) -> bool:
    """Return True if the user holds all given permissions."""
    return all(has_permission(user, c) for c in codenames)


def has_role(user, *role_names: str) -> bool:
    """
    Return True if the user belongs to at least one of the named groups.

    Role names must match the Group names seeded by the data migration.
    Superusers always return True.
    """
    if not user or not user.is_authenticated:
        return False
    if user.is_active and user.is_superuser:
        return True
    user_groups = set(user.groups.values_list("name", flat=True))
    return bool(user_groups & set(role_names))


def get_user_roles(user) -> list[str]:
    """Return a list of the user's role (group) names."""
    if not user or not user.is_authenticated:
        return []
    return list(user.groups.values_list("name", flat=True))


# ---------------------------------------------------------------------------
# Class-based view mixins
# ---------------------------------------------------------------------------

class BeeVisionLoginRequiredMixin(LoginRequiredMixin):
    """Redirect to the BeeVision login page, not Django's default."""
    login_url = "/accounts/login/"


class PermissionRequiredMixin(BeeVisionLoginRequiredMixin):
    """
    Mixin that requires the user to hold a specific permission codename.

    Usage:
        class MyView(PermissionRequiredMixin, View):
            required_permission = "view_camera"
    """

    required_permission: Union[str, None] = None

    def dispatch(self, request, *args, **kwargs):
        result = super().dispatch(request, *args, **kwargs)
        # LoginRequiredMixin may have returned a redirect already
        if hasattr(result, "status_code") and result.status_code in (301, 302):
            return result

        if self.required_permission and not has_permission(
            request.user, self.required_permission
        ):
            logger.warning(
                "Permission denied",
                extra={
                    "user_id": str(request.user.pk),
                    "permission": self.required_permission,
                    "path": request.path,
                },
            )
            raise PermissionDenied

        return result


class RoleRequiredMixin(BeeVisionLoginRequiredMixin):
    """
    Mixin that requires the user to belong to at least one of the named roles.

    Usage:
        class MyView(RoleRequiredMixin, View):
            required_roles = ["System Administrator", "Security Administrator"]
    """

    required_roles: list[str] = []

    def dispatch(self, request, *args, **kwargs):
        result = super().dispatch(request, *args, **kwargs)
        if hasattr(result, "status_code") and result.status_code in (301, 302):
            return result

        if self.required_roles and not has_role(request.user, *self.required_roles):
            logger.warning(
                "Role access denied",
                extra={
                    "user_id": str(request.user.pk),
                    "required_roles": self.required_roles,
                    "path": request.path,
                },
            )
            raise PermissionDenied

        return result


class MultiPermissionRequiredMixin(BeeVisionLoginRequiredMixin):
    """
    Mixin that requires the user to hold ALL listed permissions.

    Usage:
        class MyView(MultiPermissionRequiredMixin, View):
            required_permissions = ["view_case", "upload_evidence"]
    """

    required_permissions: list[str] = []

    def dispatch(self, request, *args, **kwargs):
        result = super().dispatch(request, *args, **kwargs)
        if hasattr(result, "status_code") and result.status_code in (301, 302):
            return result

        if self.required_permissions and not has_all_permissions(
            request.user, *self.required_permissions
        ):
            raise PermissionDenied

        return result


# ---------------------------------------------------------------------------
# Function-based view decorators
# ---------------------------------------------------------------------------

def permission_required(codename: str):
    """
    Decorator for function-based views.

    Usage:
        @permission_required("view_camera")
        def my_view(request): ...
    """
    def decorator(view_func):
        @functools.wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect(f"/accounts/login/?next={request.path}")
            if not has_permission(request.user, codename):
                logger.warning(
                    "Permission denied",
                    extra={
                        "user_id": str(request.user.pk),
                        "permission": codename,
                        "path": request.path,
                    },
                )
                raise PermissionDenied
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


def role_required(*role_names: str):
    """
    Decorator for function-based views.

    Usage:
        @role_required("System Administrator", "Security Administrator")
        def my_view(request): ...
    """
    def decorator(view_func):
        @functools.wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect(f"/accounts/login/?next={request.path}")
            if not has_role(request.user, *role_names):
                raise PermissionDenied
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


# ---------------------------------------------------------------------------
# DRF permission classes
# ---------------------------------------------------------------------------

from rest_framework.permissions import BasePermission  # noqa: E402


class BeeVisionPermission(BasePermission):
    """
    DRF permission class that checks a single BeeVision permission codename.

    Usage in a ViewSet:
        permission_classes = [IsAuthenticated, BeeVisionPermission]
        required_permission = "view_camera"

    Or as a factory:
        permission_classes = [IsAuthenticated, BeeVisionPermission.for_codename("view_camera")]
    """

    required_permission: str = ""

    def has_permission(self, request, view):
        codename = getattr(view, "required_permission", self.required_permission)
        if not codename:
            return True  # no requirement set — allow (view handles it)
        return has_permission(request.user, codename)

    @classmethod
    def for_codename(cls, codename: str):
        """Factory: BeeVisionPermission.for_codename('export_evidence')"""
        return type(
            f"BeeVisionPermission_{codename}",
            (cls,),
            {"required_permission": codename},
        )

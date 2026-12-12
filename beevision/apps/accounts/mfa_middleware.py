"""
BeeVision — MFA enforcement middleware.

Privileged roles are required to have MFA enabled.
If a privileged user logs in without MFA enabled, they are redirected
to the MFA setup page on every request until they complete enrollment.

Privileged roles are determined by checking Django group membership
against BEEVISION_MFA_REQUIRED_GROUPS (set in base.py from Role seeds).
"""

import logging

from django.conf import settings
from django.shortcuts import redirect

logger = logging.getLogger("beevision.accounts.mfa")

# Paths that must always be accessible (login, MFA setup/verify, static, health)
_MFA_EXEMPT_PREFIXES = (
    "/accounts/login/",
    "/accounts/logout/",
    "/accounts/mfa/",
    "/accounts/password/",
    "/static/",
    "/health/",
    "/metrics",
    "/admin/",
    "/__debug__/",
)

# Default privileged group names — mirrors the Role seeds in RBAC module.
# Override via settings.BEEVISION_MFA_REQUIRED_GROUPS if needed.
_DEFAULT_PRIVILEGED_GROUPS = {
    "System Administrator",
    "Security Administrator",
    "Operations Supervisor",
    "Investigator",
    "Evidence Officer",
}


class MFAEnforcementMiddleware:
    """
    Redirect privileged users to MFA setup if they haven't enabled MFA.

    This middleware only acts on authenticated users who belong to a
    privileged group. All other users are unaffected.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.required_groups: set[str] = set(
            getattr(settings, "BEEVISION_MFA_REQUIRED_GROUPS", _DEFAULT_PRIVILEGED_GROUPS)
        )

    def __call__(self, request):
        if self._should_enforce(request):
            logger.warning(
                "Privileged user without MFA redirected to setup",
                extra={"user_id": str(request.user.pk), "path": request.path},
            )
            return redirect("accounts:mfa_setup")

        return self.get_response(request)

    def _should_enforce(self, request) -> bool:
        # MFA enforcement is controlled by BEEVISION_MFA_REQUIRED setting.
        # Set to False in development; True in production.
        from django.conf import settings as django_settings
        if not getattr(django_settings, "BEEVISION_MFA_REQUIRED", True):
            return False

        if not request.user.is_authenticated:
            return False

        # Don't redirect away from exempt paths
        if any(request.path.startswith(p) for p in _MFA_EXEMPT_PREFIXES):
            return False

        # MFA already enabled — no enforcement needed
        if request.user.mfa_enabled:
            return False

        # Superusers always require MFA
        if request.user.is_superuser:
            return True

        # Check group membership against privileged set
        user_groups = set(request.user.groups.values_list("name", flat=True))
        return bool(user_groups & self.required_groups)

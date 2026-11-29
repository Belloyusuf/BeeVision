"""
BeeVision — Accounts middleware.

SessionTimeoutMiddleware enforces the inactivity timeout defined in
BEEVISION_SESSION_INACTIVITY_TIMEOUT (seconds). It runs on every
authenticated request and logs the user out if the session is stale.
"""

import logging

from django.conf import settings
from django.contrib.auth import logout as django_logout
from django.shortcuts import redirect
from django.utils import timezone

logger = logging.getLogger("beevision.accounts")

# Paths exempt from the inactivity check to avoid redirect loops
_EXEMPT_PATHS = {
    "/accounts/login/",
    "/accounts/logout/",
    "/health/",
    "/metrics",
}


class SessionTimeoutMiddleware:
    """
    Invalidates sessions that have been inactive longer than
    BEEVISION_SESSION_INACTIVITY_TIMEOUT seconds.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.timeout = getattr(settings, "BEEVISION_SESSION_INACTIVITY_TIMEOUT", 1800)

    def __call__(self, request):
        if (
            request.user.is_authenticated
            and request.path not in _EXEMPT_PATHS
            and not request.path.startswith("/static/")
        ):
            last_activity_key = "_session_last_activity"
            now = timezone.now().timestamp()
            last_activity = request.session.get(last_activity_key)

            if last_activity and (now - last_activity) > self.timeout:
                logger.info(
                    "Session invalidated due to inactivity",
                    extra={"user_id": str(request.user.pk), "path": request.path},
                )
                django_logout(request)
                return redirect(f"/accounts/login/?next={request.path}&reason=timeout")

            request.session[last_activity_key] = now

        return self.get_response(request)

"""
BeeVision — DRF custom exception handler.

Returns consistent JSON error shapes and suppresses internal detail
in production responses to avoid leaking stack information.
"""

import logging

from django.conf import settings
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger("beevision.infrastructure")


def api_exception_handler(exc, context):
    """
    Wraps DRF's default exception handler.

    - Adds a 'status_code' field to every error response.
    - Logs unhandled (5xx) exceptions with request context.
    - Suppresses internal detail in non-DEBUG environments.
    """
    response = drf_exception_handler(exc, context)

    if response is not None:
        # Normalise the response body
        if isinstance(response.data, dict):
            response.data["status_code"] = response.status_code
        else:
            response.data = {
                "detail": response.data,
                "status_code": response.status_code,
            }
        return response

    # DRF returned None — unhandled exception (500-class)
    request = context.get("request")
    logger.exception(
        "Unhandled API exception",
        extra={
            "request_id": getattr(request, "request_id", None),
            "path": getattr(request, "path", None),
            "method": getattr(request, "method", None),
        },
    )

    error_detail = "An unexpected error occurred." if not settings.DEBUG else str(exc)
    return Response(
        {"detail": error_detail, "status_code": 500},
        status=500,
    )

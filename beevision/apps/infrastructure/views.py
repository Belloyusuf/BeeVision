"""
BeeVision — Infrastructure views.

Health check endpoint used by Docker, load balancers, and monitoring.
"""

import logging
import time

from django.db import connection, OperationalError
from django.core.cache import cache
from django.http import JsonResponse
from django.views import View

logger = logging.getLogger("beevision.infrastructure")


class HealthCheckView(View):
    """
    GET /health/

    Returns a JSON summary of platform component health.
    HTTP 200 when all required components are healthy.
    HTTP 503 when any required component is unavailable.

    This endpoint does NOT require authentication — it must be reachable
    by load balancers and container orchestration systems.
    Nginx should block this path from external internet access.
    """

    # Components checked in this view
    REQUIRED = {"database", "cache"}

    def get(self, request, *args, **kwargs):
        checks = {}
        overall_ok = True

        # --- Database ---
        checks["database"] = self._check_database()

        # --- Cache (Redis) ---
        checks["cache"] = self._check_cache()

        # Determine overall status
        for name, result in checks.items():
            if name in self.REQUIRED and not result["ok"]:
                overall_ok = False

        status_code = 200 if overall_ok else 503
        payload = {
            "status": "ok" if overall_ok else "degraded",
            "components": checks,
        }

        if status_code != 200:
            logger.warning("Health check degraded", extra={"components": checks})

        return JsonResponse(payload, status=status_code)

    @staticmethod
    def _check_database() -> dict:
        start = time.monotonic()
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            latency_ms = round((time.monotonic() - start) * 1000, 2)
            return {"ok": True, "latency_ms": latency_ms}
        except OperationalError as exc:
            return {"ok": False, "error": str(exc)}

    @staticmethod
    def _check_cache() -> dict:
        start = time.monotonic()
        probe_key = "_beevision_health_probe"
        try:
            cache.set(probe_key, "1", timeout=5)
            value = cache.get(probe_key)
            latency_ms = round((time.monotonic() - start) * 1000, 2)
            if value != "1":
                return {"ok": False, "error": "cache read/write mismatch"}
            return {"ok": True, "latency_ms": latency_ms}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

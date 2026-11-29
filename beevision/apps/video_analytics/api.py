"""
BeeVision — Video analytics internal ingest API.

This endpoint is called by the AI Service to submit detected events.
It is NOT a public API — it is an internal service-to-service endpoint
authenticated by a static service token.

The AI Service POSTs events here; Django stores them and queues
notification evaluation via Celery.
"""

import logging

from django.utils.dateparse import parse_datetime
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import status as http_status

from .services import ingest_event
from .tasks import evaluate_notification_rules_for_event

logger = logging.getLogger("beevision.video_analytics.api")


class InternalServiceTokenPermission:
    """
    DRF permission: validates a static service token from the Authorization header.
    Token is set via AI_SERVICE_API_TOKEN in settings/environment.
    """

    def has_permission(self, request, view):
        from django.conf import settings
        expected = getattr(settings, "AI_SERVICE_API_TOKEN", "")
        if not expected:
            # Token not configured — block all requests (fail closed)
            return False
        auth = request.META.get("HTTP_AUTHORIZATION", "")
        return auth == f"Bearer {expected}"


class AnalyticsEventIngestView(APIView):
    """
    POST /api/analytics/events/ingest/

    Accepts a single analytics event from the AI Service.

    Request body:
        {
            "camera_id":        "<uuid>",
            "configuration_id": "<uuid>",
            "model_identifier": "yolov8-person-detect",
            "model_version":    "1.0.0",
            "task_type":        "person",
            "confidence":       0.87,
            "occurred_at":      "2026-11-28T14:30:00Z",
            "payload":          {"boxes": [[x1,y1,x2,y2]], "count": 1},
            "frame_ref":        "frames/cam-code/2026-11-28/abc123.jpg"
        }

    Returns 201 on success, 400 on validation failure, 403 on auth failure.
    """

    authentication_classes = []
    permission_classes = [InternalServiceTokenPermission]

    def post(self, request):
        d = request.data

        required = ["camera_id", "configuration_id", "model_identifier",
                    "model_version", "task_type", "confidence", "occurred_at"]
        missing = [f for f in required if not d.get(f)]
        if missing:
            return Response(
                {"error": f"Missing required fields: {missing}"},
                status=http_status.HTTP_400_BAD_REQUEST,
            )

        occurred_at = parse_datetime(d["occurred_at"])
        if not occurred_at:
            return Response(
                {"error": "Invalid occurred_at datetime format. Use ISO 8601."},
                status=http_status.HTTP_400_BAD_REQUEST,
            )

        try:
            confidence = float(d["confidence"])
            if not (0.0 <= confidence <= 1.0):
                raise ValueError
        except (ValueError, TypeError):
            return Response(
                {"error": "confidence must be a float between 0.0 and 1.0"},
                status=http_status.HTTP_400_BAD_REQUEST,
            )

        event = ingest_event(
            camera_id=d["camera_id"],
            configuration_id=d["configuration_id"],
            model_identifier=d["model_identifier"],
            model_version=d["model_version"],
            task_type=d["task_type"],
            confidence=confidence,
            occurred_at=occurred_at,
            payload=d.get("payload", {}),
            frame_ref=d.get("frame_ref", ""),
        )

        if event is None:
            # Silently discarded (below threshold or config not found)
            return Response({"status": "discarded"}, status=http_status.HTTP_200_OK)

        # Queue async notification evaluation
        evaluate_notification_rules_for_event.delay(str(event.pk))

        return Response(
            {"status": "accepted", "event_id": str(event.pk)},
            status=http_status.HTTP_201_CREATED,
        )


class AnalyticsEventBatchIngestView(APIView):
    """
    POST /api/analytics/events/ingest/batch/

    Accept up to 50 events in a single batch. Each is processed
    independently — partial failures are reported without aborting the batch.
    """

    authentication_classes = []
    permission_classes = [InternalServiceTokenPermission]

    def post(self, request):
        events = request.data.get("events", [])
        if not isinstance(events, list):
            return Response({"error": "events must be a list"}, status=400)
        if len(events) > 50:
            return Response({"error": "Maximum 50 events per batch"}, status=400)

        results = {"accepted": 0, "discarded": 0, "errors": []}

        for i, ev in enumerate(events):
            occurred_at = parse_datetime(ev.get("occurred_at", ""))
            if not occurred_at:
                results["errors"].append({"index": i, "error": "invalid occurred_at"})
                continue

            try:
                confidence = float(ev.get("confidence", 0))
            except (ValueError, TypeError):
                results["errors"].append({"index": i, "error": "invalid confidence"})
                continue

            event = ingest_event(
                camera_id=ev.get("camera_id", ""),
                configuration_id=ev.get("configuration_id", ""),
                model_identifier=ev.get("model_identifier", ""),
                model_version=ev.get("model_version", ""),
                task_type=ev.get("task_type", ""),
                confidence=confidence,
                occurred_at=occurred_at,
                payload=ev.get("payload", {}),
                frame_ref=ev.get("frame_ref", ""),
            )

            if event:
                evaluate_notification_rules_for_event.delay(str(event.pk))
                results["accepted"] += 1
            else:
                results["discarded"] += 1

        status_code = http_status.HTTP_200_OK if not results["errors"] else http_status.HTTP_207_MULTI_STATUS
        return Response(results, status=status_code)

"""
BeeVision — Gateway API views.

These endpoints are called by regional gateway nodes, not by browser operators.
All endpoints require GatewayTokenAuthentication.
"""

import logging

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import status as http_status

from .authentication import GatewayTokenAuthentication
from .models import GatewaySyncEvent
from .services import process_heartbeat, process_sync_events

logger = logging.getLogger("beevision.gateways.api")


class GatewayHeartbeatView(APIView):
    """
    POST /gateways/heartbeat/

    Called by a gateway every 30 seconds to report it is alive.
    Updates last_heartbeat_at and sets status to ACTIVE.

    Request body (JSON):
        {
            "firmware_version": "1.2.3",   // optional
            "camera_count": 12,            // optional — informational
            "metadata": {}                 // optional — arbitrary key/value
        }

    Response 200:
        {"status": "ok", "gateway_id": "<uuid>", "gateway_code": "<code>"}
    """

    authentication_classes = [GatewayTokenAuthentication]
    permission_classes     = [IsAuthenticated]

    def post(self, request):
        gateway = request.auth  # set by GatewayTokenAuthentication
        firmware = request.data.get("firmware_version", "")
        metadata = request.data.get("metadata", {})

        process_heartbeat(gateway, firmware_version=firmware, metadata=metadata)

        return Response({
            "status": "ok",
            "gateway_id": str(gateway.pk),
            "gateway_code": gateway.code,
        })


class GatewayCameraStatusView(APIView):
    """
    POST /gateways/camera-status/

    Report a camera connectivity change detected by the gateway.

    Request body (JSON):
        {
            "camera_code": "ABJ-CENTRAL-0142",
            "status": "offline",
            "reason": "Connection refused"
        }
    """

    authentication_classes = [GatewayTokenAuthentication]
    permission_classes     = [IsAuthenticated]

    def post(self, request):
        from beevision.apps.cameras.models import Camera
        from beevision.apps.cameras.services import transition_camera_status

        gateway     = request.auth
        camera_code = request.data.get("camera_code")
        new_status  = request.data.get("status")
        reason      = request.data.get("reason", "")

        if not camera_code or not new_status:
            return Response(
                {"error": "camera_code and status are required."},
                status=http_status.HTTP_400_BAD_REQUEST,
            )

        try:
            camera = Camera.objects.get(code=camera_code, gateway=gateway)
        except Camera.DoesNotExist:
            return Response(
                {"error": f"Camera '{camera_code}' not found on this gateway."},
                status=http_status.HTTP_404_NOT_FOUND,
            )

        try:
            transition_camera_status(camera, new_status, reason=f"Gateway report: {reason}")
        except ValueError as exc:
            return Response(
                {"error": str(exc)},
                status=http_status.HTTP_400_BAD_REQUEST,
            )

        return Response({"status": "ok", "camera_code": camera_code, "new_status": new_status})


class GatewaySyncView(APIView):
    """
    POST /gateways/sync/

    Called by a gateway after reconnecting from an outage.
    Accepts a batch of queued events and processes them.

    Request body (JSON):
        {
            "events": [
                {
                    "event_type": "camera_status_change",
                    "payload": {"camera_code": "...", "status": "offline"},
                    "occurred_at": "2026-11-28T14:35:00Z"
                },
                ...
            ]
        }
    """

    authentication_classes = [GatewayTokenAuthentication]
    permission_classes     = [IsAuthenticated]

    def post(self, request):
        from django.utils.dateparse import parse_datetime

        gateway = request.auth
        events  = request.data.get("events", [])

        if not isinstance(events, list):
            return Response(
                {"error": "events must be a list."},
                status=http_status.HTTP_400_BAD_REQUEST,
            )

        created = 0
        for ev in events:
            event_type  = ev.get("event_type")
            payload     = ev.get("payload", {})
            occurred_at = ev.get("occurred_at")

            if not event_type or not occurred_at:
                continue

            parsed_dt = parse_datetime(occurred_at)
            if not parsed_dt:
                continue

            GatewaySyncEvent.objects.create(
                gateway=gateway,
                event_type=event_type,
                payload=payload,
                occurred_at=parsed_dt,
            )
            created += 1

        processed = process_sync_events(gateway)

        logger.info(
            "Gateway sync completed",
            extra={
                "gateway_id": str(gateway.pk),
                "events_received": created,
                "events_processed": processed,
            },
        )
        return Response({
            "status": "ok",
            "events_received": created,
            "events_processed": processed,
        })

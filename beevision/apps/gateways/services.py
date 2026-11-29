"""
BeeVision — Gateway service layer.
"""

import logging
from typing import Optional

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from .models import Gateway, GatewayStatus, GatewaySyncEvent

logger = logging.getLogger("beevision.gateways")
User = get_user_model()


def provision_gateway(
    name: str,
    code: str,
    organization_id,
    registrar: User,
    location_id=None,
    config: Optional[dict] = None,
) -> tuple[Gateway, str]:
    """
    Create a new gateway and generate its initial API token.

    Returns (gateway, plaintext_token).
    The plaintext token is returned ONCE here — it is not stored anywhere.
    The caller is responsible for delivering it securely to the gateway operator.
    """
    plaintext, token_hash = Gateway.generate_token()

    gateway = Gateway.objects.create(
        name=name,
        code=code,
        organization_id=organization_id,
        location_id=location_id,
        api_token_hash=token_hash,
        status=GatewayStatus.PENDING,
        config=config or {},
        registered_by=registrar,
    )

    logger.info(
        "Gateway provisioned",
        extra={
            "gateway_id": str(gateway.pk),
            "code": code,
            "registrar": str(registrar.pk),
        },
    )
    return gateway, plaintext


def rotate_gateway_token(gateway: Gateway, actor: User) -> tuple[Gateway, str]:
    """
    Rotate the gateway API token. Returns (gateway, new_plaintext_token).
    Old token is immediately invalidated.
    """
    plaintext, token_hash = Gateway.generate_token()
    gateway.api_token_hash = token_hash
    gateway.save(update_fields=["api_token_hash", "updated_at"])

    logger.info(
        "Gateway token rotated",
        extra={"gateway_id": str(gateway.pk), "actor": str(actor.pk)},
    )
    return gateway, plaintext


def process_heartbeat(gateway: Gateway, firmware_version: str = "", metadata: Optional[dict] = None) -> Gateway:
    """
    Record a heartbeat from a gateway and update its status.
    Called by the heartbeat API endpoint after token authentication.
    """
    gateway.last_heartbeat_at = timezone.now()
    gateway.status = GatewayStatus.ACTIVE
    if firmware_version:
        gateway.firmware_version = firmware_version
    gateway.save(update_fields=["last_heartbeat_at", "status", "firmware_version", "updated_at"])

    logger.debug(
        "Gateway heartbeat received",
        extra={"gateway_id": str(gateway.pk), "code": gateway.code},
    )
    return gateway


def process_sync_events(gateway: Gateway) -> int:
    """
    Process queued sync events from a reconnecting gateway.
    Returns the number of events processed.
    """
    events = GatewaySyncEvent.objects.filter(
        gateway=gateway, processed=False
    ).order_by("occurred_at")

    processed_count = 0
    for event in events:
        try:
            _dispatch_sync_event(gateway, event)
            event.processed = True
            event.synced_at = timezone.now()
            event.save(update_fields=["processed", "synced_at"])
            processed_count += 1
        except Exception as exc:
            logger.error(
                "Failed to process gateway sync event",
                extra={
                    "gateway_id": str(gateway.pk),
                    "event_id": str(event.pk),
                    "event_type": event.event_type,
                    "error": str(exc),
                },
            )

    logger.info(
        "Gateway sync events processed",
        extra={"gateway_id": str(gateway.pk), "count": processed_count},
    )
    return processed_count


def _dispatch_sync_event(gateway: Gateway, event: GatewaySyncEvent) -> None:
    """
    Route a sync event to the appropriate handler based on event_type.
    Extended as new event types are added in later stages.
    """
    if event.event_type == "camera_status_change":
        _handle_camera_status_change(gateway, event.payload)
    else:
        logger.warning(
            "Unknown gateway sync event type — skipping",
            extra={"event_type": event.event_type, "gateway_id": str(gateway.pk)},
        )


def _handle_camera_status_change(gateway: Gateway, payload: dict) -> None:
    """Update a camera's status based on a gateway-reported change."""
    from beevision.apps.cameras.models import Camera
    from beevision.apps.cameras.services import transition_camera_status

    camera_code = payload.get("camera_code")
    new_status  = payload.get("status")
    if not camera_code or not new_status:
        return

    try:
        camera = Camera.objects.get(code=camera_code, gateway=gateway)
        transition_camera_status(camera, new_status, reason="Gateway sync event")
    except Camera.DoesNotExist:
        logger.warning(
            "Gateway sync: camera not found",
            extra={"camera_code": camera_code, "gateway_id": str(gateway.pk)},
        )
    except ValueError as exc:
        logger.warning(
            "Gateway sync: invalid status transition",
            extra={"camera_code": camera_code, "error": str(exc)},
        )


def get_gateway_summary() -> dict:
    """Return summary counts for the dashboard widget."""
    from django.db.models import Count
    counts = (
        Gateway.objects
        .filter(is_active=True)
        .values("status")
        .annotate(count=Count("id"))
    )
    result = {s: 0 for s in GatewayStatus.values}
    for row in counts:
        result[row["status"]] = row["count"]
    return result

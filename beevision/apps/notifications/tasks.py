"""
BeeVision — Notification Celery tasks.
"""

import logging

from celery import shared_task
from django.utils import timezone

logger = logging.getLogger("beevision.notifications.tasks")


@shared_task(name="notifications.deliver_notification")
def deliver_notification(notification_id: str) -> dict:
    """
    Deliver a single notification via its configured channel.
    Returns a status dict.
    """
    from beevision.apps.notifications.models import Notification, Channel

    try:
        notif = Notification.objects.select_related("recipient", "rule").get(pk=notification_id)
    except Notification.DoesNotExist:
        logger.warning("deliver_notification: not found", extra={"id": notification_id})
        return {"status": "not_found"}

    if notif.channel == Channel.IN_APP:
        return _deliver_in_app(notif)
    elif notif.channel == Channel.EMAIL:
        return _deliver_email(notif)
    else:
        return {"status": "unknown_channel", "channel": notif.channel}


def _deliver_in_app(notif) -> dict:
    """
    Push an in-app notification via Django Channels WebSocket.
    Falls back to marking as delivered without push if Channels is unavailable.
    """
    try:
        from channels.layers import get_channel_layer
        from asgiref.sync import async_to_sync

        channel_layer = get_channel_layer()
        if channel_layer:
            async_to_sync(channel_layer.group_send)(
                f"notifications_{notif.recipient.pk}",
                {
                    "type":    "notification.message",
                    "id":      str(notif.pk),
                    "subject": notif.subject,
                    "body":    notif.body,
                    "event_type": notif.event_type,
                },
            )
    except Exception as exc:
        logger.warning(
            "In-app push failed (channel layer unavailable)",
            extra={"notification_id": str(notif.pk), "error": str(exc)},
        )

    notif.delivered_at = timezone.now()
    notif.save(update_fields=["delivered_at"])
    return {"status": "delivered", "channel": "in_app"}


def _deliver_email(notif) -> dict:
    """Send an email notification via Django's email backend."""
    from django.conf import settings
    try:
        from django.core.mail import send_mail

        recipient_email = notif.recipient.email
        if not recipient_email:
            notif.delivery_error = "No email address"
            notif.save(update_fields=["delivery_error"])
            return {"status": "skipped", "reason": "no_email"}

        send_mail(
            subject=f"[BeeVision] {notif.subject}",
            message=notif.body,
            from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "beevision@beesolvix.com"),
            recipient_list=[recipient_email],
            fail_silently=False,
        )
        notif.delivered_at = timezone.now()
        notif.save(update_fields=["delivered_at"])
        return {"status": "delivered", "channel": "email"}

    except Exception as exc:
        error_msg = str(exc)[:300]
        notif.delivery_error = error_msg
        notif.save(update_fields=["delivery_error"])
        logger.error(
            "Email delivery failed",
            extra={"notification_id": str(notif.pk), "error": error_msg},
        )
        return {"status": "failed", "error": error_msg}


@shared_task(name="notifications.dispatch_event")
def dispatch_event_task(event_type: str, event_data: dict, organization_id: str = None) -> int:
    """Async wrapper for services.dispatch_event. Called by other tasks."""
    from beevision.apps.notifications.services import dispatch_event
    return dispatch_event(event_type, event_data, organization_id)

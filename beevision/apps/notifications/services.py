"""
BeeVision — Notification service layer.

Rule evaluation pipeline:
  1. Event fires (camera offline, incident created, analytics event, etc.)
  2. evaluate_rules(event_type, event_data) finds matching active rules.
  3. For each rule → find target users by role + org scope.
  4. For each user × channel → create Notification record.
  5. Celery tasks dispatch in-app (via channel layer) and email notifications.
"""

import logging
from typing import Optional

from django.contrib.auth import get_user_model
from django.utils import timezone

from .models import Channel, EventType, Notification, NotificationRule

logger = logging.getLogger("beevision.notifications")

User = get_user_model()


# ---------------------------------------------------------------------------
# Core rule evaluation
# ---------------------------------------------------------------------------

def dispatch_event(
    event_type: str,
    event_data: dict,
    organization_id: Optional[str] = None,
) -> int:
    """
    Evaluate all active rules for event_type, create Notification records,
    and queue delivery tasks.

    Returns the number of notifications created.
    Called by Celery tasks after each significant system event.
    """
    rules = NotificationRule.objects.filter(event_type=event_type, is_active=True)
    total = 0

    for rule in rules:
        # Check org scope
        if rule.org_targets and organization_id:
            if str(organization_id) not in [str(o) for o in rule.org_targets]:
                continue

        # Check condition filter
        if not rule.matches_condition(event_data):
            continue

        # Find recipient users
        recipients = _find_recipients(rule, organization_id)

        for user in recipients:
            for channel in rule.channels:
                notif = _create_notification(rule, user, channel, event_type, event_data)
                if notif:
                    _queue_delivery(notif)
                    total += 1

    if total:
        logger.info(
            "Notifications dispatched",
            extra={"event_type": event_type, "count": total},
        )
    return total


def _find_recipients(rule: NotificationRule, organization_id: Optional[str]) -> list:
    """Find users to notify based on role_targets and org scope."""
    if not rule.role_targets:
        return []

    from django.contrib.auth.models import Group

    groups = Group.objects.filter(name__in=rule.role_targets)
    users_qs = User.objects.filter(
        groups__in=groups,
        is_active=True,
        is_service_account=False,
    ).distinct()

    if organization_id:
        users_qs = users_qs.filter(organization_id=organization_id)

    return list(users_qs)


def _create_notification(
    rule: NotificationRule,
    user: User,
    channel: str,
    event_type: str,
    event_data: dict,
) -> Optional[Notification]:
    """Build the notification subject/body and create the record."""
    subject, body = _render_message(event_type, event_data)

    return Notification.objects.create(
        rule=rule,
        recipient=user,
        channel=channel,
        subject=subject,
        body=body,
        event_type=event_type,
        event_data=event_data,
    )


def _render_message(event_type: str, event_data: dict) -> tuple[str, str]:
    """Generate a subject and body for a notification event."""
    templates = {
        EventType.CAMERA_OFFLINE: (
            "Camera offline: {camera_code}",
            "Camera {camera_code} at {location} went offline at {timestamp}.",
        ),
        EventType.GATEWAY_DISCONNECTED: (
            "Gateway disconnected: {gateway_code}",
            "Gateway {gateway_code} has not sent a heartbeat since {timestamp}.",
        ),
        EventType.SYSTEM_HEALTH: (
            "System health warning",
            "A system health alert has been triggered: {detail}",
        ),
        EventType.AI_EVENT: (
            "AI event requires review: {task_type} on {camera_code}",
            "An AI analytics event ({task_type}, confidence {confidence}) requires human review. Camera: {camera_code}.",
        ),
        EventType.INCIDENT_CREATED: (
            "New incident: {reference}",
            "Incident {reference} ({severity}) has been created: {title}.",
        ),
        EventType.INCIDENT_UPDATED: (
            "Incident updated: {reference}",
            "Incident {reference} has been updated. New status: {status}.",
        ),
        EventType.EVIDENCE_UPLOADED: (
            "New evidence uploaded: {evidence_code}",
            "Evidence item {evidence_code} has been uploaded by {uploaded_by}.",
        ),
    }

    subj_tpl, body_tpl = templates.get(event_type, ("{event_type}", "{event_type} event occurred."))
    try:
        subject = subj_tpl.format(**event_data, event_type=event_type)
        body    = body_tpl.format(**event_data, event_type=event_type)
    except KeyError:
        subject = f"BeeVision notification: {event_type}"
        body    = f"Event type: {event_type}\nData: {event_data}"

    return subject[:200], body


def _queue_delivery(notification: Notification) -> None:
    """Queue async delivery for a notification."""
    from beevision.apps.notifications.tasks import deliver_notification
    deliver_notification.delay(str(notification.pk))


# ---------------------------------------------------------------------------
# In-app notification helpers
# ---------------------------------------------------------------------------

def get_unread_count(user) -> int:
    return Notification.objects.filter(
        recipient=user, channel=Channel.IN_APP, read_at__isnull=True
    ).count()


def get_recent_notifications(user, limit: int = 20) -> list:
    return list(
        Notification.objects
        .filter(recipient=user, channel=Channel.IN_APP)
        .order_by("-created_at")[:limit]
    )


def mark_notification_read(notification: Notification, user) -> bool:
    """Mark a notification as read. Returns True if the user owns it."""
    if notification.recipient != user:
        return False
    if not notification.is_read:
        notification.read_at = timezone.now()
        notification.save(update_fields=["read_at"])
    return True


def mark_all_read(user) -> int:
    """Mark all unread in-app notifications as read. Returns count updated."""
    return Notification.objects.filter(
        recipient=user, channel=Channel.IN_APP, read_at__isnull=True
    ).update(read_at=timezone.now())


# ---------------------------------------------------------------------------
# Seed default notification rules
# ---------------------------------------------------------------------------

DEFAULT_RULES = [
    {
        "name":        "Camera offline → Control Room",
        "event_type":  EventType.CAMERA_OFFLINE,
        "role_targets": ["Control Room Operator", "Operations Supervisor"],
        "channels":    [Channel.IN_APP],
        "condition":   {},
    },
    {
        "name":        "Gateway disconnected → Technical Engineer",
        "event_type":  EventType.GATEWAY_DISCONNECTED,
        "role_targets": ["Technical Engineer", "Operations Supervisor"],
        "channels":    [Channel.IN_APP, Channel.EMAIL],
        "condition":   {},
    },
    {
        "name":        "High-severity AI event → Supervisors",
        "event_type":  EventType.AI_EVENT,
        "role_targets": ["Operations Supervisor", "Control Room Operator"],
        "channels":    [Channel.IN_APP],
        "condition":   {},
    },
    {
        "name":        "Critical incident → Supervisors",
        "event_type":  EventType.INCIDENT_CREATED,
        "role_targets": ["Operations Supervisor"],
        "channels":    [Channel.IN_APP, Channel.EMAIL],
        "condition":   {"severity": "critical"},
    },
    {
        "name":        "Evidence uploaded → Evidence Officers",
        "event_type":  EventType.EVIDENCE_UPLOADED,
        "role_targets": ["Evidence Officer"],
        "channels":    [Channel.IN_APP],
        "condition":   {},
    },
]


def seed_default_notification_rules() -> int:
    """Seed default notification rules. Idempotent."""
    created = 0
    for defn in DEFAULT_RULES:
        _, was_created = NotificationRule.objects.get_or_create(
            name=defn["name"],
            defaults={
                "event_type":  defn["event_type"],
                "role_targets": defn["role_targets"],
                "channels":    defn["channels"],
                "condition":   defn["condition"],
                "is_active":   True,
            },
        )
        if was_created:
            created += 1
    logger.info(f"Seeded {created} notification rules")
    return created

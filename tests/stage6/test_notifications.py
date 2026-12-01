"""
Stage 6 — Notification rule engine tests.
"""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

from beevision.apps.notifications.models import (
    Channel, EventType, Notification, NotificationRule
)
from beevision.apps.notifications.services import (
    dispatch_event, get_unread_count, mark_notification_read, mark_all_read,
    seed_default_notification_rules
)
from beevision.apps.organizations.models import Organization, OrgType

User = get_user_model()


def make_org(code="NOTIFORG"):
    return Organization.objects.create(name=f"Notif Org {code}", code=code, org_type=OrgType.NATIONAL)

def user_with_role(role_name, username=None, org=None):
    import uuid
    username = username or f"nu_{uuid.uuid4().hex[:6]}"
    group, _ = Group.objects.get_or_create(name=role_name)
    u = User.objects.create_user(username, f"{username}@t.test", "Pass123!")
    u.groups.add(group)
    if org:
        u.organization = org
        u.save()
    return u


# ---------------------------------------------------------------------------
# Rule matching
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_rule_matches_condition_exact():
    rule = NotificationRule(
        name="test",
        event_type=EventType.INCIDENT_CREATED,
        condition={"severity": "critical"},
        role_targets=[],
        channels=[Channel.IN_APP],
    )
    assert rule.matches_condition({"severity": "critical"}) is True
    assert rule.matches_condition({"severity": "medium"}) is False


@pytest.mark.django_db
def test_rule_empty_condition_always_matches():
    rule = NotificationRule(
        name="test",
        event_type=EventType.CAMERA_OFFLINE,
        condition={},
        role_targets=[],
        channels=[Channel.IN_APP],
    )
    assert rule.matches_condition({"camera_code": "ABC-001"}) is True
    assert rule.matches_condition({}) is True


# ---------------------------------------------------------------------------
# dispatch_event creates notifications
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_dispatch_event_creates_notifications_for_matching_roles():
    org = make_org("DISPATCH")
    operator = user_with_role("Control Room Operator", org=org)

    # Create a rule targeting Control Room Operators
    rule = NotificationRule.objects.create(
        name="Camera offline test rule",
        event_type=EventType.CAMERA_OFFLINE,
        role_targets=["Control Room Operator"],
        channels=[Channel.IN_APP],
        condition={},
        is_active=True,
    )

    count = dispatch_event(
        EventType.CAMERA_OFFLINE,
        {"camera_code": "TEST-001", "location": "Site A", "timestamp": "2026-11-28T12:00:00"},
        organization_id=str(org.pk),
    )
    assert count >= 1
    assert Notification.objects.filter(recipient=operator, event_type=EventType.CAMERA_OFFLINE).exists()


@pytest.mark.django_db
def test_dispatch_event_respects_condition_filter():
    org = make_org("CONDFILTER")
    supervisor = user_with_role("Operations Supervisor", org=org)

    # Rule only fires for critical incidents
    NotificationRule.objects.create(
        name="Critical incident rule",
        event_type=EventType.INCIDENT_CREATED,
        role_targets=["Operations Supervisor"],
        channels=[Channel.IN_APP],
        condition={"severity": "critical"},
        is_active=True,
    )

    # Dispatch a medium-severity incident — should NOT trigger
    count_medium = dispatch_event(
        EventType.INCIDENT_CREATED,
        {"reference": "INC-001", "title": "X", "severity": "medium"},
        organization_id=str(org.pk),
    )
    assert count_medium == 0

    # Dispatch a critical incident — should trigger
    count_critical = dispatch_event(
        EventType.INCIDENT_CREATED,
        {"reference": "INC-002", "title": "X", "severity": "critical"},
        organization_id=str(org.pk),
    )
    assert count_critical >= 1


@pytest.mark.django_db
def test_inactive_rule_not_evaluated():
    org = make_org("INACTIVE")
    user_with_role("Control Room Operator", org=org)

    NotificationRule.objects.create(
        name="Inactive rule",
        event_type=EventType.CAMERA_OFFLINE,
        role_targets=["Control Room Operator"],
        channels=[Channel.IN_APP],
        condition={},
        is_active=False,  # disabled
    )
    count = dispatch_event(
        EventType.CAMERA_OFFLINE,
        {"camera_code": "X", "location": "", "timestamp": ""},
        organization_id=str(org.pk),
    )
    assert count == 0


# ---------------------------------------------------------------------------
# In-app read/unread
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_get_unread_count():
    org = make_org("UNREAD")
    user = User.objects.create_user("unreaduser", "ur@t.test", "Pass123!")
    Notification.objects.create(
        recipient=user, channel=Channel.IN_APP,
        subject="Test", body="Test", event_type=EventType.CAMERA_OFFLINE,
    )
    assert get_unread_count(user) == 1


@pytest.mark.django_db
def test_mark_notification_read():
    org = make_org("READTEST")
    user = User.objects.create_user("readuser", "ru@t.test", "Pass123!")
    notif = Notification.objects.create(
        recipient=user, channel=Channel.IN_APP,
        subject="Mark read test", body="Body", event_type=EventType.AI_EVENT,
    )
    assert notif.is_read is False
    mark_notification_read(notif, user)
    notif.refresh_from_db()
    assert notif.is_read is True


@pytest.mark.django_db
def test_mark_notification_read_wrong_user():
    user1 = User.objects.create_user("nr_user1", "u1@t.test", "Pass123!")
    user2 = User.objects.create_user("nr_user2", "u2@t.test", "Pass123!")
    notif = Notification.objects.create(
        recipient=user1, channel=Channel.IN_APP,
        subject="Wrong user", body="Body", event_type=EventType.AI_EVENT,
    )
    result = mark_notification_read(notif, user2)
    assert result is False


@pytest.mark.django_db
def test_mark_all_read():
    user = User.objects.create_user("allread", "ar@t.test", "Pass123!")
    for i in range(3):
        Notification.objects.create(
            recipient=user, channel=Channel.IN_APP,
            subject=f"Notif {i}", body="Body", event_type=EventType.AI_EVENT,
        )
    marked = mark_all_read(user)
    assert marked == 3
    assert get_unread_count(user) == 0


# ---------------------------------------------------------------------------
# Default rules seed
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_seed_default_rules_idempotent():
    count1 = seed_default_notification_rules()
    count2 = seed_default_notification_rules()  # second call should create nothing new
    assert count2 == 0
    assert NotificationRule.objects.count() >= count1

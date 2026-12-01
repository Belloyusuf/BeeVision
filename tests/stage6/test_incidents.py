"""
Stage 6 — Incident workflow tests.
"""

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from beevision.apps.incidents.models import (
    Incident, IncidentNote, IncidentActivityLog, IncidentStatus, INCIDENT_TRANSITIONS
)
from beevision.apps.incidents.services import (
    create_incident, transition_incident, assign_incident, add_note
)
from beevision.apps.organizations.models import Organization, OrgType

User = get_user_model()


def make_org(code="INCORG"):
    return Organization.objects.create(name=f"Inc Org {code}", code=code, org_type=OrgType.NATIONAL)

def make_su(username="incsu"):
    return User.objects.create_superuser(username, f"{username}@t.test", "Pass123!")


# ---------------------------------------------------------------------------
# State machine
# ---------------------------------------------------------------------------

def test_incident_transitions_complete():
    """Every reachable status has at least one outbound transition."""
    outbound = {from_s for from_s, _ in INCIDENT_TRANSITIONS}
    for status in [IncidentStatus.OPEN, IncidentStatus.IN_PROGRESS, IncidentStatus.ESCALATED, IncidentStatus.RESOLVED]:
        assert status in outbound, f"{status} has no outbound transition"


@pytest.mark.django_db
def test_create_incident_generates_reference():
    org = make_org("CREF")
    su = make_su("crefsu")
    incident, error = create_incident(
        actor=su, organization=org,
        title="Test Incident", description="Test description",
        category="intrusion", severity="medium",
        occurred_at=timezone.now(),
    )
    assert error is None
    assert incident.reference.startswith("INC-")
    assert incident.status == IncidentStatus.OPEN


@pytest.mark.django_db
def test_create_incident_requires_permission():
    org = make_org("CPERM")
    plain = User.objects.create_user("noadd", "na@t.test", "Pass123!")
    incident, error = create_incident(
        actor=plain, organization=org,
        title="X", description="X", category="other",
        severity="low", occurred_at=timezone.now(),
    )
    assert incident is None
    assert "permission" in error.lower()


@pytest.mark.django_db
def test_valid_status_transition():
    org = make_org("TRANS")
    su = make_su("transsu")
    incident, _ = create_incident(
        actor=su, organization=org,
        title="Transition test", description="X",
        category="other", severity="low", occurred_at=timezone.now(),
    )
    incident, error = transition_incident(incident, su, IncidentStatus.IN_PROGRESS)
    assert error is None
    assert incident.status == IncidentStatus.IN_PROGRESS


@pytest.mark.django_db
def test_invalid_status_transition():
    org = make_org("INVTRANS")
    su = make_su("invtranssu")
    incident, _ = create_incident(
        actor=su, organization=org,
        title="X", description="X", category="other",
        severity="low", occurred_at=timezone.now(),
    )
    # Cannot go directly from OPEN to CLOSED
    incident, error = transition_incident(incident, su, IncidentStatus.CLOSED)
    assert error is not None
    assert "Cannot transition" in error


@pytest.mark.django_db
def test_resolve_sets_resolved_at():
    org = make_org("RESOLV")
    su = make_su("resolvsu")
    incident, _ = create_incident(
        actor=su, organization=org,
        title="X", description="X", category="other",
        severity="low", occurred_at=timezone.now(),
    )
    transition_incident(incident, su, IncidentStatus.IN_PROGRESS)
    incident, error = transition_incident(incident, su, IncidentStatus.RESOLVED, reason="All clear")
    assert error is None
    assert incident.resolved_at is not None
    assert incident.resolution_summary == "All clear"


# ---------------------------------------------------------------------------
# Assignment
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_assign_incident_auto_progresses():
    org = make_org("ASSIGN")
    su = make_su("assignsu")
    incident, _ = create_incident(
        actor=su, organization=org,
        title="X", description="X", category="other",
        severity="low", occurred_at=timezone.now(),
    )
    assert incident.status == IncidentStatus.OPEN
    officer = User.objects.create_user("officer1", "o1@t.test", "Pass123!")
    incident, error = assign_incident(incident, su, officer)
    assert error is None
    assert incident.assigned_to == officer
    assert incident.status == IncidentStatus.IN_PROGRESS


# ---------------------------------------------------------------------------
# Notes (append-only)
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_add_note_creates_record():
    org = make_org("NOTES")
    su = make_su("notesu")
    incident, _ = create_incident(
        actor=su, organization=org,
        title="X", description="X", category="other",
        severity="low", occurred_at=timezone.now(),
    )
    note, error = add_note(incident, su, "This is a note.")
    assert error is None
    assert note.body == "This is a note."


@pytest.mark.django_db
def test_note_is_append_only():
    org = make_org("ANOTES")
    su = make_su("anotesu")
    incident, _ = create_incident(
        actor=su, organization=org,
        title="X", description="X", category="other",
        severity="low", occurred_at=timezone.now(),
    )
    note, _ = add_note(incident, su, "Original note.")
    with pytest.raises(RuntimeError, match="append-only"):
        note.body = "Tampered"
        note.save()


@pytest.mark.django_db
def test_note_delete_blocked():
    org = make_org("DNOTES")
    su = make_su("dnotesu")
    incident, _ = create_incident(
        actor=su, organization=org,
        title="X", description="X", category="other",
        severity="low", occurred_at=timezone.now(),
    )
    note, _ = add_note(incident, su, "Cannot delete.")
    with pytest.raises(RuntimeError):
        note.delete()


# ---------------------------------------------------------------------------
# Activity log
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_incident_creation_writes_activity_log():
    org = make_org("ACTLOG")
    su = make_su("actlogsu")
    incident, _ = create_incident(
        actor=su, organization=org,
        title="Activity test", description="X",
        category="other", severity="low", occurred_at=timezone.now(),
    )
    logs = IncidentActivityLog.objects.filter(incident=incident)
    assert logs.count() >= 1
    assert logs.first().action == "created"

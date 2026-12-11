"""
BeeVision — Incident service layer.
"""

import logging
from typing import Optional

from django.db import transaction
from django.utils import timezone

from beevision.apps.accounts.permissions import has_permission
from beevision.apps.audit_logs.services import audit_log

from .models import (
    Incident, IncidentActivityLog, IncidentCamera,
    IncidentNote, IncidentStatus, INCIDENT_TRANSITIONS,
)

logger = logging.getLogger("beevision.incidents")


def create_incident(
    actor,
    organization,
    title: str,
    description: str,
    category: str,
    severity: str,
    occurred_at,
    location=None,
    coordinates=None,
) -> tuple[Optional[Incident], Optional[str]]:
    """Create a new incident. Returns (incident, error)."""
    if not has_permission(actor, "add_incident"):
        return None, "You do not have permission to create incidents."

    with transaction.atomic():
        incident = Incident.objects.create(
            reference=Incident.generate_reference(),
            organization=organization,
            title=title,
            description=description,
            category=category,
            severity=severity,
            occurred_at=occurred_at,
            location=location,
            coordinates=coordinates,
            status=IncidentStatus.OPEN,
            created_by=actor,
        )
        _log_activity(incident, actor, "created", {"title": title, "severity": severity})

    audit_log(
        action="incident_created",
        actor=actor,
        object_type="incident",
        object_id=incident.pk,
        object_repr=incident.reference,
        detail={"category": category, "severity": severity},
    )

    # Dispatch notification to relevant roles
    from beevision.apps.notifications.tasks import dispatch_event_task
    from beevision.apps.notifications.models import EventType
    dispatch_event_task.delay(
        EventType.INCIDENT_CREATED,
        {"reference": incident.reference, "title": title, "severity": severity},
        str(organization.pk),
    )
    logger.info("Incident created", extra={"reference": incident.reference, "actor": actor.username})
    return incident, None


def transition_incident(
    incident: Incident,
    actor,
    new_status: str,
    reason: str = "",
) -> tuple[Incident, Optional[str]]:
    """
    Transition an incident to a new status.
    Returns (incident, error).
    """
    if not has_permission(actor, "assign_incident") and not has_permission(actor, "resolve_incident"):
        return incident, "You do not have permission to update incident status."

    if not incident.can_transition_to(new_status):
        return incident, (
            f"Cannot transition from '{incident.status}' to '{new_status}'. "
            f"Check the incident state machine."
        )

    old_status = incident.status
    incident.status = new_status

    if new_status == IncidentStatus.RESOLVED:
        incident.resolved_at = timezone.now()
        if reason:
            incident.resolution_summary = reason

    incident.save(update_fields=["status", "resolved_at", "resolution_summary", "updated_at"])
 
    _log_activity(incident, actor, "status_changed", {
        "from": old_status, "to": new_status, "reason": reason
    })
    audit_log(
        action="incident_status_changed",
        actor=actor,
        object_type="incident",
        object_id=incident.pk,
        object_repr=incident.reference,
        detail={"from": old_status, "to": new_status},
    )
    return incident, None


def assign_incident(incident: Incident, actor, assignee) -> tuple[Incident, Optional[str]]:
    """Assign the incident to an officer."""
    if not has_permission(actor, "assign_incident"):
        return incident, "You do not have permission to assign incidents."

    old_assignee = incident.assigned_to.username if incident.assigned_to else None
    incident.assigned_to = assignee
    # Auto-transition to in_progress if still open
    if incident.status == IncidentStatus.OPEN:
        incident.status = IncidentStatus.IN_PROGRESS
    incident.save(update_fields=["assigned_to", "status", "updated_at"])

    _log_activity(incident, actor, "assigned", {
        "from": old_assignee, "to": assignee.username
    })
    return incident, None


def add_note(incident: Incident, actor, body: str) -> tuple[Optional[IncidentNote], Optional[str]]:
    """Add an append-only note to an incident."""
    if not has_permission(actor, "view_incident"):
        return None, "You do not have permission to add notes."
    if not body.strip():
        return None, "Note body cannot be empty."

    note = IncidentNote.objects.create(incident=incident, author=actor, body=body.strip())
    _log_activity(incident, actor, "note_added", {"note_id": str(note.pk)})
    return note, None


def link_camera(incident: Incident, actor, camera) -> tuple[bool, Optional[str]]:
    """Link a camera to an incident."""
    if not has_permission(actor, "assign_incident"):
        return False, "Insufficient permission."

    from beevision.apps.organizations.services import get_accessible_org_ids
    if camera.organization_id not in get_accessible_org_ids(actor):
        return False, "Camera is not in your accessible scope."

    IncidentCamera.objects.get_or_create(
        incident=incident, camera=camera,
        defaults={"added_by": actor},
    )
    _log_activity(incident, actor, "camera_linked", {"camera_code": camera.code})
    return True, None


def escalate_from_analytics(analytics_event, actor) -> tuple[Optional[Incident], Optional[str]]:
    """
    Create an incident from an escalated analytics event.
    Sets the event's incident FK and transitions the event to ESCALATED.
    """
    if not has_permission(actor, "add_incident"):
        return None, "Insufficient permission."

    incident, error = create_incident(
        actor=actor,
        organization=analytics_event.camera.organization,
        title=f"AI event: {analytics_event.task_type.replace('_', ' ').title()} — {analytics_event.camera.code}",
        description=(
            f"Incident created from analytics event {analytics_event.pk}. "
            f"Model: {analytics_event.model_identifier} v{analytics_event.model_version}. "
            f"Confidence: {analytics_event.confidence}."
        ),
        category="suspicious",
        severity="medium",
        occurred_at=analytics_event.occurred_at,
    )
    if error:
        return None, error

    # Link camera
    link_camera(incident, actor, analytics_event.camera)

    # Update the analytics event
    analytics_event.incident = incident
    analytics_event.save(update_fields=["incident"])

    return incident, None


def get_incident_counts_by_status(user) -> dict:
    """Return {status: count} for all incidents in user scope."""
    from django.db.models import Count
    from beevision.apps.organizations.services import get_accessible_org_ids

    org_ids = get_accessible_org_ids(user)
    rows = (
        Incident.objects
        .filter(organization_id__in=org_ids)
        .values("status")
        .annotate(count=Count("id"))
    )
    result = {s: 0 for s in IncidentStatus.values}
    for row in rows:
        result[row["status"]] = row["count"]
    return result


def _log_activity(incident: Incident, actor, action: str, detail: dict) -> None:
    IncidentActivityLog.objects.create(
        incident=incident, actor=actor, action=action, detail=detail
    )

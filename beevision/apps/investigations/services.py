"""
BeeVision — Investigation service layer.
"""

import logging
from typing import Optional

from django.db import transaction
from django.utils import timezone

from beevision.apps.accounts.permissions import has_permission
from beevision.apps.audit_logs.services import audit_log

from .models import (
    ApprovalDecision, CaseApproval, CaseCamera, CaseInvestigator,
    CaseNote, CaseStatus, InvestigationCase,
)

logger = logging.getLogger("beevision.investigations")


def create_case(
    actor,
    organization,
    title: str,
    lead_investigator,
    summary: str = "",
    incident=None,
) -> tuple[Optional[InvestigationCase], Optional[str]]:
    """Create a new investigation case. Returns (case, error)."""
    if not has_permission(actor, "create_case"):
        return None, "You do not have permission to create cases."

    with transaction.atomic():
        case = InvestigationCase.objects.create(
            reference=InvestigationCase.generate_reference(),
            organization=organization,
            title=title,
            summary=summary,
            lead_investigator=lead_investigator,
            created_by=actor,
            incident=incident,
            status=CaseStatus.OPEN,
        )
        # Lead investigator is automatically an investigator on the case
        CaseInvestigator.objects.create(case=case, investigator=lead_investigator, added_by=actor)

    audit_log(
        action="case_created",
        actor=actor,
        object_type="investigation_case",
        object_id=case.pk,
        object_repr=case.reference,
        detail={"title": title, "lead": lead_investigator.username},
    )
    logger.info("Case created", extra={"reference": case.reference})
    return case, None


def add_camera_to_case(
    case: InvestigationCase,
    actor,
    camera,
    start_time,
    end_time,
) -> tuple[Optional[CaseCamera], Optional[str]]:
    """
    Add a camera to a case with an authorized time window.
    Investigators can ONLY access footage within this window.
    """
    if not has_permission(actor, "manage_case"):
        return None, "You do not have permission to manage case scope."

    if end_time <= start_time:
        return None, "end_time must be after start_time."

    # Verify camera is accessible to the actor's org scope
    from beevision.apps.organizations.services import get_accessible_org_ids
    if camera.organization_id not in get_accessible_org_ids(actor):
        return None, f"Camera {camera.code} is not accessible to you."

    cc, created = CaseCamera.objects.get_or_create(
        case=case,
        camera=camera,
        defaults={"start_time": start_time, "end_time": end_time, "added_by": actor},
    )
    if not created:
        # Update the time window
        cc.start_time = start_time
        cc.end_time   = end_time
        cc.save(update_fields=["start_time", "end_time"])

    audit_log(
        action="case_camera_added",
        actor=actor,
        object_type="investigation_case",
        object_id=case.pk,
        object_repr=case.reference,
        detail={"camera_code": camera.code, "start": start_time.isoformat(), "end": end_time.isoformat()},
    )
    return cc, None


def add_investigator(case: InvestigationCase, actor, investigator) -> tuple[bool, Optional[str]]:
    """Add an investigator to the case."""
    if not has_permission(actor, "manage_case"):
        return False, "Insufficient permission."

    CaseInvestigator.objects.get_or_create(
        case=case, investigator=investigator, defaults={"added_by": actor}
    )
    audit_log(
        action="case_investigator_added",
        actor=actor,
        object_type="investigation_case",
        object_id=case.pk,
        object_repr=case.reference,
        detail={"investigator": investigator.username},
    )
    return True, None


def add_case_note(case: InvestigationCase, actor, body: str) -> tuple[Optional[CaseNote], Optional[str]]:
    """Add an append-only note to a case."""
    if not has_permission(actor, "view_case"):
        return None, "Insufficient permission."
    if not body.strip():
        return None, "Note body cannot be empty."
    note = CaseNote.objects.create(case=case, author=actor, body=body.strip())
    return note, None


def close_case(
    case: InvestigationCase,
    actor,
    summary: str = "",
) -> tuple[InvestigationCase, Optional[str]]:
    """Submit the case for closure review."""
    if not has_permission(actor, "close_case"):
        return case, "You do not have permission to close cases."
    if case.status == CaseStatus.CLOSED:
        return case, "Case is already closed."

    case.status  = CaseStatus.UNDER_REVIEW
    case.summary = summary or case.summary
    case.save(update_fields=["status", "summary", "updated_at"])

    audit_log(
        action="case_submitted_for_closure",
        actor=actor,
        object_type="investigation_case",
        object_id=case.pk,
        object_repr=case.reference,
    )
    return case, None


def approve_case_closure(
    case: InvestigationCase,
    actor,
    decision: str,
    note: str = "",
) -> tuple[Optional[CaseApproval], Optional[str]]:
    """Record an approval decision for case closure."""
    required_roles = {"System Administrator", "Security Administrator", "Operations Supervisor"}
    from beevision.apps.accounts.permissions import has_role
    if not has_role(actor, *required_roles):
        return None, "Only supervisory roles can approve case closure."

    approval = CaseApproval.objects.create(
        case=case, approver=actor, decision=decision, note=note
    )
    if decision == ApprovalDecision.APPROVED:
        case.status   = CaseStatus.CLOSED
        case.closed_at = timezone.now()
        case.save(update_fields=["status", "closed_at", "updated_at"])
        audit_log(
            action="case_closed",
            actor=actor,
            object_type="investigation_case",
            object_id=case.pk,
            object_repr=case.reference,
        )

    return approval, None


def get_case_camera_scope(case: InvestigationCase, camera) -> Optional[CaseCamera]:
    """Return the CaseCamera for a camera in this case, or None if not in scope."""
    return CaseCamera.objects.filter(case=case, camera=camera).first()


def assert_investigator_camera_access(case: InvestigationCase, actor, camera, timestamp=None) -> Optional[str]:
    """
    Enforce that an investigator may access a camera at an optional timestamp.
    Returns an error string if access is denied, None if allowed.
    """
    # Lead investigator and assigned investigators have case-scoped access
    is_on_case = CaseInvestigator.objects.filter(case=case, investigator=actor).exists()
    # Supervisory roles and system admins bypass scope check
    from beevision.apps.accounts.permissions import has_role
    is_supervisor = has_role(actor, "System Administrator", "Security Administrator", "Operations Supervisor")

    if not is_on_case and not is_supervisor:
        return "You are not assigned to this investigation case."

    scope = get_case_camera_scope(case, camera)
    if scope is None:
        return f"Camera {camera.code} is not in the scope of case {case.reference}."

    if timestamp and not scope.contains_timestamp(timestamp):
        return (
            f"Timestamp {timestamp} is outside the authorized window "
            f"({scope.start_time} → {scope.end_time}) for camera {camera.code}."
        )
    return None

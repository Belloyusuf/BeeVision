"""
Stage 6 — Investigation case tests.
"""

import pytest
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.utils import timezone

from beevision.apps.cameras.models import Camera, CameraStatus, CameraProtocol
from beevision.apps.incidents.models import IncidentStatus
from beevision.apps.investigations.models import CaseStatus, InvestigationCase, CaseCamera
from beevision.apps.investigations.services import (
    create_case, add_camera_to_case, assert_investigator_camera_access,
    add_case_note, close_case, approve_case_closure
)
from beevision.apps.organizations.models import Organization, OrgType

User = get_user_model()


def make_org(code="INVORG"):
    return Organization.objects.create(name=f"Inv Org {code}", code=code, org_type=OrgType.NATIONAL)

def make_camera(org, code="INV-CAM"):
    return Camera.objects.create(
        code=code, name="Inv Camera", organization=org,
        status=CameraStatus.AUTHORIZED, primary_protocol=CameraProtocol.MOCK,
    )

def make_su(username="invsu"):
    return User.objects.create_superuser(username, f"{username}@t.test", "Pass123!")

def make_supervisor(username="invsup"):
    group, _ = Group.objects.get_or_create(name="Operations Supervisor")
    user = User.objects.create_user(username, f"{username}@t.test", "Pass123!")
    user.groups.add(group)
    return user


# ---------------------------------------------------------------------------
# Case creation
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_create_case_generates_reference():
    org = make_org("CCASE")
    su = make_su("ccasesu")
    case, error = create_case(
        actor=su, organization=org,
        title="Test Case", lead_investigator=su,
    )
    assert error is None
    assert case.reference.startswith("CASE-")
    assert case.status == CaseStatus.OPEN


@pytest.mark.django_db
def test_create_case_auto_adds_lead():
    from beevision.apps.investigations.models import CaseInvestigator
    org = make_org("CLEAD")
    su = make_su("cleadsu")
    case, _ = create_case(
        actor=su, organization=org,
        title="Lead Test", lead_investigator=su,
    )
    assert CaseInvestigator.objects.filter(case=case, investigator=su).exists()


@pytest.mark.django_db
def test_create_case_requires_permission():
    org = make_org("CPERM")
    plain = User.objects.create_user("noinvperm", "ni@t.test", "Pass123!")
    case, error = create_case(
        actor=plain, organization=org,
        title="X", lead_investigator=plain,
    )
    assert case is None
    assert "permission" in error.lower()


# ---------------------------------------------------------------------------
# Camera scope
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_add_camera_to_case():
    org = make_org("CSCOPE")
    su = make_su("cscopesu")
    cam = make_camera(org, "CS-001")
    case, _ = create_case(actor=su, organization=org, title="Scope test", lead_investigator=su)

    start = timezone.now() - timedelta(days=7)
    end   = timezone.now()
    cc, error = add_camera_to_case(case, su, cam, start, end)
    assert error is None
    assert cc.camera == cam


@pytest.mark.django_db
def test_camera_scope_time_window_validation():
    org = make_org("TWIN")
    su = make_su("twinsu")
    cam = make_camera(org, "TW-001")
    case, _ = create_case(actor=su, organization=org, title="Time win", lead_investigator=su)

    start = timezone.now()
    end   = start - timedelta(hours=1)   # end before start — invalid
    cc, error = add_camera_to_case(case, su, cam, start, end)
    assert cc is None
    assert "end_time" in error.lower()


@pytest.mark.django_db
def test_assert_investigator_camera_access_outside_window():
    org = make_org("TSWIN")
    su = make_su("tswinsu")
    cam = make_camera(org, "SW-001")
    case, _ = create_case(actor=su, organization=org, title="Window test", lead_investigator=su)

    start = timezone.now() - timedelta(days=7)
    end   = timezone.now() - timedelta(days=1)
    add_camera_to_case(case, su, cam, start, end)

    # Timestamp outside the window
    outside_ts = timezone.now()  # today, but window ended yesterday
    error = assert_investigator_camera_access(case, su, cam, outside_ts)
    assert error is not None
    assert "outside" in error.lower()


@pytest.mark.django_db
def test_assert_investigator_camera_access_camera_not_in_scope():
    org = make_org("NOSC")
    su  = make_su("noscsu")
    cam = make_camera(org, "NS-001")
    case, _ = create_case(actor=su, organization=org, title="No scope", lead_investigator=su)
    # Camera not added to case scope
    error = assert_investigator_camera_access(case, su, cam, timezone.now())
    assert error is not None
    assert "not in the scope" in error


# ---------------------------------------------------------------------------
# Closure workflow
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_close_case_transitions_to_under_review():
    org = make_org("CLOSE")
    su = make_su("closesu")
    case, _ = create_case(actor=su, organization=org, title="Close test", lead_investigator=su)
    case, error = close_case(case, su, summary="All done")
    assert error is None
    assert case.status == CaseStatus.UNDER_REVIEW


@pytest.mark.django_db
def test_approve_closure_requires_supervisory_role():
    org = make_org("APROV")
    su = make_su("aprovsu")
    plain = User.objects.create_user("plainsup", "ps@t.test", "Pass123!")
    case, _ = create_case(actor=su, organization=org, title="Approval test", lead_investigator=su)
    close_case(case, su)
    approval, error = approve_case_closure(case, plain, "approved")
    assert approval is None
    assert error is not None


@pytest.mark.django_db
def test_supervisor_can_approve_closure():
    org = make_org("SAPROV")
    su = make_su("saprovsu")
    supervisor = make_supervisor("saprovsuper")
    case, _ = create_case(actor=su, organization=org, title="Supervisor approval", lead_investigator=su)
    close_case(case, su)
    approval, error = approve_case_closure(case, supervisor, "approved", note="Looks good")
    assert error is None
    case.refresh_from_db()
    assert case.status == CaseStatus.CLOSED

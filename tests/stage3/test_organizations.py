"""
Stage 3 — Organizations model and service tests.
"""

import uuid
import pytest

from beevision.apps.organizations.models import Organization, OrgType


def make_org(name, code, org_type=OrgType.NATIONAL, parent=None):
    return Organization.objects.create(
        name=name, code=code, org_type=org_type, parent=parent
    )


@pytest.mark.django_db
def test_organization_creation():
    org = make_org("DSS National HQ", "DSS-NAT", OrgType.NATIONAL)
    assert org.pk is not None
    assert isinstance(org.pk, uuid.UUID)
    assert str(org) == "DSS National HQ (DSS-NAT)"


@pytest.mark.django_db
def test_organization_hierarchy():
    national = make_org("DSS National", "DSS-NAT")
    regional = make_org("DSS NW Zone",  "DSS-NW",   OrgType.REGIONAL,      national)
    state    = make_org("Kano Command", "DSS-KN",   OrgType.STATE_COMMAND,  regional)
    unit     = make_org("Kano Unit A",  "DSS-KN-A", OrgType.UNIT,           state)

    ancestors = unit.get_ancestors()
    assert [a.code for a in ancestors] == ["DSS-NAT", "DSS-NW", "DSS-KN"]


@pytest.mark.django_db
def test_get_all_descendants_ids():
    nat = make_org("National", "NAT")
    reg = make_org("Region",   "REG", OrgType.REGIONAL,      nat)
    st  = make_org("State",    "ST",  OrgType.STATE_COMMAND,  reg)

    desc = nat.get_all_descendants_ids()
    assert reg.pk in desc
    assert st.pk in desc
    assert nat.pk not in desc


@pytest.mark.django_db
def test_get_accessible_org_ids_superuser_sees_all():
    from django.contrib.auth import get_user_model
    from beevision.apps.organizations.services import get_accessible_org_ids

    User = get_user_model()
    make_org("Org A", "OA")
    make_org("Org B", "OB")

    su = User.objects.create_superuser("suorg", "su@t.test", "Pass123!")
    ids = get_accessible_org_ids(su)
    assert len(ids) >= 2


@pytest.mark.django_db
def test_get_accessible_org_ids_scoped_user():
    from django.contrib.auth import get_user_model
    from beevision.apps.organizations.services import get_accessible_org_ids

    User = get_user_model()
    org_a  = make_org("Org A", "SCOPEA")
    child  = make_org("Child A", "SCOPEA-C", OrgType.UNIT, org_a)
    make_org("Unrelated", "UNREL")

    u = User.objects.create_user("scopeduser", "sc@t.test", "Pass123!")
    u.organization = org_a
    u.save()

    ids = get_accessible_org_ids(u)
    assert org_a.pk in ids
    assert child.pk in ids


@pytest.mark.django_db
def test_filter_by_org_scope():
    from django.contrib.auth import get_user_model
    from beevision.apps.organizations.services import filter_by_org_scope

    User = get_user_model()
    org_a  = make_org("FScope A", "FSA")
    org_b  = make_org("FScope B", "FSB")

    u = User.objects.create_user("fscope", "fs@t.test", "Pass123!")
    u.organization = org_a
    u.save()

    # Filter organizations queryset
    qs = filter_by_org_scope(Organization.objects.all(), u)
    codes = set(qs.values_list("code", flat=True))
    assert "FSA" in codes
    assert "FSB" not in codes

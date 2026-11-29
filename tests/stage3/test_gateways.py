"""
Stage 3 — Gateway model, authentication, and heartbeat tests.
"""

import json
import pytest
from django.contrib.auth import get_user_model

from beevision.apps.gateways.models import Gateway, GatewayStatus
from beevision.apps.gateways.services import provision_gateway, process_heartbeat, rotate_gateway_token
from beevision.apps.organizations.models import Organization, OrgType

User = get_user_model()


def make_su():
    return User.objects.create_superuser("gwsu", "gwsu@t.test", "Pass123!")


def make_org():
    return Organization.objects.create(name="GW Org", code="GWORG", org_type=OrgType.NATIONAL)


# ---------------------------------------------------------------------------
# Token generation and verification
# ---------------------------------------------------------------------------

def test_gateway_token_generation():
    plaintext, digest = Gateway.generate_token()
    assert len(plaintext) == 64  # 32 bytes hex
    import hashlib
    assert hashlib.sha256(plaintext.encode()).hexdigest() == digest


def test_gateway_token_different_each_call():
    p1, h1 = Gateway.generate_token()
    p2, h2 = Gateway.generate_token()
    assert p1 != p2
    assert h1 != h2


@pytest.mark.django_db
def test_gateway_verify_token_correct():
    org = make_org()
    su = make_su()
    gw, plaintext = provision_gateway("Test GW", "GW-001", org.pk, su)
    assert gw.verify_token(plaintext) is True


@pytest.mark.django_db
def test_gateway_verify_token_wrong():
    org = make_org()
    su = make_su()
    gw, _ = provision_gateway("Test GW", "GW-002", org.pk, su)
    assert gw.verify_token("wrong_token_value") is False


# ---------------------------------------------------------------------------
# Provisioning
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_provision_gateway_creates_pending():
    org = make_org()
    su = make_su()
    gw, plaintext = provision_gateway("HQ Gateway", "GW-003", org.pk, su)

    assert gw.status == GatewayStatus.PENDING
    assert gw.api_token_hash != plaintext  # hash stored, not plaintext
    assert len(plaintext) == 64


@pytest.mark.django_db
def test_rotate_token_invalidates_old_token():
    org = make_org()
    su = make_su()
    gw, old_plaintext = provision_gateway("Rotate GW", "GW-004", org.pk, su)

    gw, new_plaintext = rotate_gateway_token(gw, su)
    assert not gw.verify_token(old_plaintext)
    assert gw.verify_token(new_plaintext)


# ---------------------------------------------------------------------------
# Heartbeat
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_heartbeat_sets_active():
    org = make_org()
    su = make_su()
    gw, _ = provision_gateway("Heartbeat GW", "GW-005", org.pk, su)
    assert gw.status == GatewayStatus.PENDING

    process_heartbeat(gw, firmware_version="1.0.0")
    assert gw.status == GatewayStatus.ACTIVE
    assert gw.last_heartbeat_at is not None
    assert gw.firmware_version == "1.0.0"


# ---------------------------------------------------------------------------
# Gateway authentication (DRF)
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_gateway_token_auth_success(rf):
    from beevision.apps.gateways.authentication import GatewayTokenAuthentication

    org = make_org()
    su = make_su()
    gw, plaintext = provision_gateway("Auth GW", "GW-006", org.pk, su)

    request = rf.post(
        "/gateways/heartbeat/",
        HTTP_AUTHORIZATION=f"GatewayToken {gw.code}:{plaintext}",
    )
    auth = GatewayTokenAuthentication()
    result = auth.authenticate(request)

    assert result is not None
    user, gateway_auth = result
    assert user is None
    assert gateway_auth.pk == gw.pk


@pytest.mark.django_db
def test_gateway_token_auth_wrong_token_raises(rf):
    from beevision.apps.gateways.authentication import GatewayTokenAuthentication
    from rest_framework.exceptions import AuthenticationFailed

    org = make_org()
    su = make_su()
    gw, _ = provision_gateway("Auth GW2", "GW-007", org.pk, su)

    request = rf.post(
        "/gateways/heartbeat/",
        HTTP_AUTHORIZATION=f"GatewayToken {gw.code}:wrongtoken",
    )
    auth = GatewayTokenAuthentication()
    with pytest.raises(AuthenticationFailed):
        auth.authenticate(request)


@pytest.mark.django_db
def test_gateway_heartbeat_view_200(client):
    from django.test import Client

    org = make_org()
    su = make_su()
    gw, plaintext = provision_gateway("HB View GW", "GW-008", org.pk, su)

    c = Client()
    response = c.post(
        "/gateways/heartbeat/",
        data=json.dumps({"firmware_version": "2.0.0"}),
        content_type="application/json",
        HTTP_AUTHORIZATION=f"GatewayToken {gw.code}:{plaintext}",
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["gateway_code"] == gw.code


@pytest.mark.django_db
def test_gateway_heartbeat_view_401_wrong_token(client):
    org = make_org()
    su = make_su()
    gw, _ = provision_gateway("HB View GW2", "GW-009", org.pk, su)

    from django.test import Client
    c = Client()
    response = c.post(
        "/gateways/heartbeat/",
        data="{}",
        content_type="application/json",
        HTTP_AUTHORIZATION=f"GatewayToken {gw.code}:badtoken",
    )
    assert response.status_code == 403

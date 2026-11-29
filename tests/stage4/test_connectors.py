"""
Stage 4 — Connector framework tests.
"""

import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings

from beevision.apps.camera_connectors.factory import get_connector, CONNECTOR_REGISTRY
from beevision.apps.camera_connectors.base import ConnectionTestResult
from beevision.apps.cameras.models import Camera, CameraStatus, CameraProtocol
from beevision.apps.organizations.models import Organization, OrgType

User = get_user_model()


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def test_factory_returns_mock_connector():
    connector = get_connector("mock")
    assert connector.protocol == "mock"


def test_factory_returns_rtsp_connector():
    connector = get_connector("rtsp")
    assert connector.protocol == "rtsp"


def test_factory_returns_onvif_connector():
    connector = get_connector("onvif_t")
    assert connector.protocol == "onvif_t"


def test_factory_unknown_protocol_raises():
    with pytest.raises(ValueError, match="No connector registered"):
        get_connector("nonexistent_protocol")


def test_registry_covers_all_camera_protocols():
    from beevision.apps.cameras.models import CameraProtocol
    for proto in ["onvif_t", "onvif_g", "rtsp", "mock"]:
        assert proto in CONNECTOR_REGISTRY, f"Protocol {proto} missing from registry"
    # 'other' intentionally has no connector — it requires a manual adapter


# ---------------------------------------------------------------------------
# Mock connector behaviour
# ---------------------------------------------------------------------------

class FakeCredential:
    """Test double for CameraCredential."""
    def __init__(self, rtsp_url="rtsp://192.168.1.100:554/stream", username="admin"):
        self.rtsp_url = rtsp_url
        self.username = username
        self.password_encrypted = b""

    def get_password(self):
        return "MockPassword123"


def test_mock_connector_test_connection_succeeds():
    connector = get_connector("mock")
    result = connector.test_connection("cam-uuid-1", FakeCredential())
    assert result.success is True
    assert result.latency_ms is not None
    assert result.manufacturer == "BeeVision Mock"


def test_mock_connector_returns_stream_url():
    connector = get_connector("mock")
    url = connector.get_stream_url("cam-uuid-1", FakeCredential(), "main")
    assert url is not None
    assert url.startswith("rtsp://")


def test_mock_connector_sub_profile_url():
    connector = get_connector("mock")
    url = connector.get_stream_url("cam-uuid-1", FakeCredential(), "sub")
    assert url is not None
    assert "sub" in url


def test_mock_connector_health_check():
    connector = get_connector("mock")
    health = connector.health_check("cam-uuid-1", FakeCredential())
    assert health.is_reachable is True
    assert health.stream_active is True


def test_mock_connector_capabilities():
    connector = get_connector("mock")
    caps = connector.get_capabilities("cam-uuid-1", FakeCredential())
    assert len(caps.profiles) == 2
    assert caps.profiles[0].is_main is True
    assert caps.profiles[1].is_main is False


# ---------------------------------------------------------------------------
# RTSP connector URL construction
# ---------------------------------------------------------------------------

def test_rtsp_embed_credentials_plain():
    from beevision.apps.camera_connectors.rtsp_connector import RTSPConnector
    url = RTSPConnector._embed_credentials(
        "rtsp://192.168.1.100:554/stream", "admin", "pass123"
    )
    assert url == "rtsp://admin:pass123@192.168.1.100:554/stream"


def test_rtsp_embed_credentials_special_chars():
    from beevision.apps.camera_connectors.rtsp_connector import RTSPConnector
    url = RTSPConnector._embed_credentials(
        "rtsp://10.0.0.5:554/cam", "user", "p@ss:w/rd"
    )
    # Special characters must be URL-encoded — never logged or broken
    assert "@" not in url.split("user:")[1].split("10.0.0.5")[0]
    assert url.startswith("rtsp://user:")
    assert url.endswith("@10.0.0.5:554/cam")


def test_rtsp_parse_host_port():
    from beevision.apps.camera_connectors.rtsp_connector import RTSPConnector
    host, port = RTSPConnector()._parse_rtsp_host("rtsp://cam.example.com:8554/path")
    assert host == "cam.example.com"
    assert port == 8554


def test_rtsp_parse_host_default_port():
    from beevision.apps.camera_connectors.rtsp_connector import RTSPConnector
    host, port = RTSPConnector()._parse_rtsp_host("rtsp://cam.example.com/path")
    assert port == 554


def test_rtsp_parse_invalid_scheme():
    from beevision.apps.camera_connectors.rtsp_connector import RTSPConnector
    with pytest.raises(ValueError, match="not RTSP"):
        RTSPConnector()._parse_rtsp_host("http://not-rtsp.com")


# ---------------------------------------------------------------------------
# Connection test service — state machine integration
# ---------------------------------------------------------------------------

@pytest.mark.django_db
@override_settings(DJANGO_SETTINGS_MODULE="beevision.config.settings.test")
def test_connection_test_transitions_registered_to_discovered():
    from beevision.apps.camera_connectors.services import test_camera_connection
    from cryptography.fernet import Fernet

    org = Organization.objects.create(name="CT Org", code="CTORG", org_type=OrgType.NATIONAL)
    su  = User.objects.create_superuser("ctsu", "ct@t.test", "Pass123!")
    cam = Camera.objects.create(
        code="CT-001", name="Conn Test", organization=org,
        primary_protocol=CameraProtocol.MOCK,
    )

    from beevision.apps.cameras.models import CameraCredential
    with override_settings(CAMERA_CREDENTIAL_ENCRYPTION_KEY=Fernet.generate_key().decode()):
        cred = CameraCredential(camera=cam, username="admin", password_encrypted=b"")
        cred.set_password("Test123!")
        cred.save()

        result = test_camera_connection(cam, su)

    assert result.success is True
    cam.refresh_from_db()
    assert cam.status == CameraStatus.DISCOVERED
    assert cam.manufacturer == "BeeVision Mock"

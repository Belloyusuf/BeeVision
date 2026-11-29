"""
BeeVision — Mock camera connector.

⚠️  DEVELOPMENT AND TESTING ONLY ⚠️

This connector simulates a camera without any real network calls.
It must NEVER be used in production. It is clearly labelled and
guarded by an environment check.

The mock produces deterministic, stable results so tests are reliable.
Stream URLs point to publicly available test RTSP streams or a local
GStreamer test pattern server — never to real camera infrastructure.
"""

import logging
import time
from typing import Optional

from django.conf import settings

from .base import (
    AbstractCameraConnector,
    CameraCapabilities,
    ConnectionTestResult,
    HealthCheckResult,
    StreamInfo,
    StreamProfile,
)

logger = logging.getLogger("beevision.camera_connectors.mock")

# A synthetic RTSP test stream URL.
# In a real dev environment this points to a local GStreamer test server.
# Change via MOCK_RTSP_URL environment variable.
_DEFAULT_MOCK_RTSP_URL = "rtsp://localhost:8554/mock_stream"


class MockCameraConnector(AbstractCameraConnector):
    """
    Mock camera connector for development and testing.

    Returns synthetic but realistic data. All methods are deterministic
    and do not make any network calls unless a real RTSP test server
    is explicitly configured via MOCK_RTSP_URL.
    """

    protocol = "mock"
    display_name = "Mock (Development Only)"

    _MOCK_PROFILES = [
        StreamProfile(
            profile_token="main",
            name="Main Stream",
            width=1920,
            height=1080,
            fps=25,
            codec="h264",
            rtsp_url=_DEFAULT_MOCK_RTSP_URL,
            is_main=True,
        ),
        StreamProfile(
            profile_token="sub",
            name="Sub Stream",
            width=640,
            height=480,
            fps=15,
            codec="h264",
            rtsp_url=f"{_DEFAULT_MOCK_RTSP_URL}_sub",
            is_main=False,
        ),
    ]

    def __init__(self):
        self._assert_not_production()

    def _assert_not_production(self):
        """Refuse to operate in a production settings environment."""
        settings_module = getattr(settings, "DJANGO_SETTINGS_MODULE",
                                  getattr(settings, "SETTINGS_MODULE", ""))
        if "production" in str(settings_module).lower():
            raise RuntimeError(
                "MockCameraConnector must not be used in a production environment. "
                "Configure a real ONVIF or RTSP connector instead."
            )

    def test_connection(self, camera_id: str, credential) -> ConnectionTestResult:
        logger.debug("Mock connection test", extra={"camera_id": camera_id})
        time.sleep(0.01)  # simulate network round-trip
        return ConnectionTestResult(
            success=True,
            latency_ms=10.0,
            manufacturer="BeeVision Mock",
            model="MockCam-1080p",
            firmware_version="mock-1.0.0",
            supported_protocols=["mock", "rtsp"],
        )

    def get_stream_url(
        self,
        camera_id: str,
        credential,
        profile_token: str = "main",
    ) -> Optional[str]:
        logger.debug(
            "Mock stream URL request",
            extra={"camera_id": camera_id, "profile": profile_token},
        )
        for profile in self._MOCK_PROFILES:
            if profile.profile_token == profile_token:
                return profile.rtsp_url
        return self._MOCK_PROFILES[0].rtsp_url

    def get_capabilities(self, camera_id: str, credential) -> CameraCapabilities:
        return CameraCapabilities(
            has_ptz=False,
            has_recording=True,
            has_analytics=False,
            has_audio=False,
            max_resolution="1920x1080",
            profiles=list(self._MOCK_PROFILES),
        )

    def health_check(self, camera_id: str, credential) -> HealthCheckResult:
        logger.debug("Mock health check", extra={"camera_id": camera_id})
        return HealthCheckResult(
            is_reachable=True,
            stream_active=True,
            resolution="1920x1080",
            fps=25,
            packet_loss_pct=0.0,
            latency_ms=10.0,
        )

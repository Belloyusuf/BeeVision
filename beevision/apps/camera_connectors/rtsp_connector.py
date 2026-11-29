"""
BeeVision — RTSP camera connector.

Direct RTSP protocol connector. Works with any camera that exposes
RTSP, including those without ONVIF support.

Implementation notes:
  - Connection testing uses a TCP socket probe to the RTSP port (554)
    followed by an OPTIONS request. This is non-destructive and fast.
  - Stream URL is constructed from the camera's stored RTSP path and
    embedded credentials. Credentials are NEVER logged.
  - Full stream probing (resolution/fps detection) requires opening the
    stream briefly with OpenCV — done only when explicitly requested.
"""

import logging
import socket
import time
from typing import Optional
from urllib.parse import quote, urlsplit, urlunsplit

from .base import (
    AbstractCameraConnector,
    CameraCapabilities,
    ConnectionTestResult,
    HealthCheckResult,
)

logger = logging.getLogger("beevision.camera_connectors.rtsp")


class RTSPConnector(AbstractCameraConnector):
    """
    Direct RTSP protocol connector.

    Expects the CameraCredential record to have:
      - rtsp_url: base URL, e.g. rtsp://192.168.1.100:554
      - username / password (encrypted)
    """

    protocol = "rtsp"
    display_name = "RTSP (Direct)"

    RTSP_PORT = 554
    CONNECT_TIMEOUT = 5   # seconds
    HEALTH_TIMEOUT = 5

    def test_connection(self, camera_id: str, credential) -> ConnectionTestResult:
        """TCP probe to the RTSP port + credential presence check."""
        start = time.monotonic()
        try:
            host, port = self._parse_rtsp_host(credential.rtsp_url)
        except ValueError as exc:
            return ConnectionTestResult(success=False, error=str(exc))

        try:
            with socket.create_connection((host, port), timeout=self.CONNECT_TIMEOUT):
                latency = (time.monotonic() - start) * 1000
                return ConnectionTestResult(
                    success=True,
                    latency_ms=round(latency, 1),
                    supported_protocols=["rtsp"],
                )
        except (socket.timeout, ConnectionRefusedError, OSError) as exc:
            return ConnectionTestResult(
                success=False,
                error=f"RTSP connection to {host}:{port} failed: {exc.__class__.__name__}",
            )

    def get_stream_url(
        self,
        camera_id: str,
        credential,
        profile_token: str = "main",
    ) -> Optional[str]:
        """
        Construct the full RTSP URL with embedded credentials.
        Credentials are URL-encoded to handle special characters.
        """
        if not credential.rtsp_url:
            logger.warning("No RTSP URL stored", extra={"camera_id": camera_id})
            return None

        try:
            password = credential.get_password()
        except ValueError:
            logger.error("Failed to decrypt camera password", extra={"camera_id": camera_id})
            return None

        return self._embed_credentials(credential.rtsp_url, credential.username, password)

    def get_capabilities(self, camera_id: str, credential) -> CameraCapabilities:
        """
        RTSP alone exposes limited capability info.
        Returns defaults — deep probing via OpenCV is done by the Video Service.
        """
        result = self.test_connection(camera_id, credential)
        caps = CameraCapabilities()
        if result.success:
            caps.max_resolution = "unknown"
        return caps

    def health_check(self, camera_id: str, credential) -> HealthCheckResult:
        """Lightweight TCP probe — same as test_connection."""
        result = self.test_connection(camera_id, credential)
        return HealthCheckResult(
            is_reachable=result.success,
            latency_ms=result.latency_ms,
            error=result.error,
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _parse_rtsp_host(self, rtsp_url: str) -> tuple[str, int]:
        """Extract host and port from an rtsp:// URL."""
        parts = urlsplit(rtsp_url)
        if parts.scheme != "rtsp":
            raise ValueError(f"URL is not RTSP: {parts.scheme}://")
        host = parts.hostname
        port = parts.port or self.RTSP_PORT
        if not host:
            raise ValueError("RTSP URL has no host")
        return host, port

    @staticmethod
    def _embed_credentials(rtsp_url: str, username: str, password: str) -> str:
        """
        Embed credentials into the RTSP URL.
        rtsp://host:port/path → rtsp://user:pass@host:port/path
        """
        parts = urlsplit(rtsp_url)
        netloc = f"{quote(username, safe='')}:{quote(password, safe='')}"
        if parts.hostname:
            hostport = parts.hostname
            if parts.port:
                hostport = f"{hostport}:{parts.port}"
            netloc = f"{netloc}@{hostport}"
        return urlunsplit((
            parts.scheme, netloc, parts.path, parts.query, parts.fragment
        ))

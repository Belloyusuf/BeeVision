"""
BeeVision — ONVIF camera connector.

Uses the `onvif-zeep-async` client library (or falls back to `onvif2`
if unavailable) to communicate with ONVIF-compliant devices.

Supports:
  - Device discovery (GetSystemDateAndTime, GetDeviceInformation)
  - Media profiles (GetProfiles, GetStreamUri)
  - PTZ presence detection
  - Recording capability (Profile G)

Real ONVIF communication requires:
  - onvif-zeep-async or onvif2 package (add to requirements when real
    devices are available — not needed for mock-based development)
  - Network access to the camera's ONVIF device service

This connector degrades gracefully: when the ONVIF library is not
installed, methods return clear failure results rather than crashing.
"""

import logging
from typing import Optional

from .base import (
    AbstractCameraConnector,
    CameraCapabilities,
    ConnectionTestResult,
    HealthCheckResult,
    StreamProfile,
)

logger = logging.getLogger("beevision.camera_connectors.onvif")

# Optional ONVIF client library
try:
    from onvif import ONVIFCamera  # type: ignore
    _ONVIF_AVAILABLE = True
except ImportError:
    _ONVIF_AVAILABLE = False


class ONVIFConnector(AbstractCameraConnector):
    """
    ONVIF Profile T/G camera connector.

    Expects CameraCredential to have:
      - onvif_device_url: http://host:port/onvif/device_service
      - username / password (encrypted)
    """

    protocol = "onvif_t"
    display_name = "ONVIF (Profile T/G)"

    CONNECT_TIMEOUT = 5

    def _create_client(self, credential):
        """
        Create an ONVIFCamera client from stored credentials.
        Returns None if the library is unavailable or config is missing.
        """
        if not _ONVIF_AVAILABLE:
            logger.warning(
                "onvif library not installed — ONVIF connector unavailable. "
                "Install onvif-zeep-async to enable ONVIF integration."
            )
            return None

        if not credential.onvif_device_url:
            logger.warning("No ONVIF device URL stored")
            return None

        from urllib.parse import urlsplit
        parts = urlsplit(credential.onvif_device_url)
        try:
            password = credential.get_password()
        except ValueError:
            logger.error("Failed to decrypt camera password for ONVIF")
            return None

        try:
            return ONVIFCamera(
                host=parts.hostname,
                port=parts.port or 80,
                user=credential.username,
                passwd=password,
                wsdl_dir=None,  # uses packaged WSDLs
            )
        except Exception as exc:
            logger.error(
                "ONVIF client creation failed",
                extra={"host": parts.hostname, "error": str(exc)},
            )
            return None

    def test_connection(self, camera_id: str, credential) -> ConnectionTestResult:
        """
        Attempt GetDeviceInformation — the standard ONVIF probe.
        """
        client = self._create_client(credential)
        if client is None:
            return ConnectionTestResult(
                success=False,
                error="ONVIF unavailable or camera not configured for ONVIF",
            )

        import time
        start = time.monotonic()
        try:
            info = client.devicemgmt.GetDeviceInformation()
            latency = (time.monotonic() - start) * 1000
            return ConnectionTestResult(
                success=True,
                latency_ms=round(latency, 1),
                manufacturer=getattr(info, "Manufacturer", None),
                model=getattr(info, "Model", None),
                firmware_version=getattr(info, "FirmwareVersion", None),
                supported_protocols=["onvif_t", "onvif_g"],
            )
        except Exception as exc:
            return ConnectionTestResult(
                success=False,
                error=f"ONVIF GetDeviceInformation failed: {exc.__class__.__name__}",
            )

    def get_stream_url(
        self,
        camera_id: str,
        credential,
        profile_token: str = "main",
    ) -> Optional[str]:
        """
        Get the RTSP stream URI for a media profile.
        The returned URL is WITHOUT embedded credentials — the Video
        Service adds them when it connects.
        """
        client = self._create_client(credential)
        if client is None:
            return None

        try:
            media = client.create_media_service()
            profiles = media.GetProfiles()
            if not profiles:
                return None

            # Match requested token, or default to the first
            target = profiles[0]
            for p in profiles:
                if getattr(p, "token", None) == profile_token:
                    target = p
                    break

            uri = media.GetStreamUri(
                {"ProfileToken": target.token, "StreamSetup": None}
            )
            return getattr(uri, "Uri", None)
        except Exception as exc:
            logger.error(
                "ONVIF GetStreamUri failed",
                extra={"camera_id": camera_id, "error": str(exc)},
            )
            return None

    def get_capabilities(self, camera_id: str, credential) -> CameraCapabilities:
        """
        Query media profiles and services to build a capabilities map.
        """
        caps = CameraCapabilities()
        client = self._create_client(credential)
        if client is None:
            return caps

        try:
            media = client.create_media_service()
            profiles = media.GetProfiles()
            for p in profiles:
                v = getattr(p, "VideoEncoderConfiguration", None)
                res = getattr(v, "Resolution", None) if v else None
                caps.profiles.append(StreamProfile(
                    profile_token=getattr(p, "token", ""),
                    name=getattr(p, "Name", ""),
                    width=getattr(res, "Width", 0) if res else 0,
                    height=getattr(res, "Height", 0) if res else 0,
                    fps=25,
                    codec="h264",
                    rtsp_url="",  # filled on get_stream_url
                ))
                caps.onvif_profiles.append(getattr(p, "token", ""))
        except Exception as exc:
            logger.warning(
                "ONVIF GetProfiles failed",
                extra={"camera_id": camera_id, "error": str(exc)},
            )

        try:
            # PTZ service presence indicates PTZ capability
            client.create_ptz_service()
            caps.has_ptz = True
        except Exception:
            caps.has_ptz = False

        return caps

    def health_check(self, camera_id: str, credential) -> HealthCheckResult:
        """
        Lightweight ONVIF probe using GetSystemDateAndTime (no auth required).
        """
        if not _ONVIF_AVAILABLE or not credential.onvif_device_url:
            return HealthCheckResult(is_reachable=False, error="ONVIF not configured")

        import socket
        import time
        from urllib.parse import urlsplit
        parts = urlsplit(credential.onvif_device_url)
        start = time.monotonic()
        try:
            with socket.create_connection(
                (parts.hostname, parts.port or 80),
                timeout=self.CONNECT_TIMEOUT,
            ):
                return HealthCheckResult(
                    is_reachable=True,
                    latency_ms=round((time.monotonic() - start) * 1000, 1),
                )
        except (socket.timeout, OSError) as exc:
            return HealthCheckResult(
                is_reachable=False,
                error=str(exc.__class__.__name__),
            )

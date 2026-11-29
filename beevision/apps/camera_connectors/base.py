"""
BeeVision — Abstract camera connector interface.

Every camera integration (ONVIF, RTSP, NVR proprietary, mock) must
implement AbstractCameraConnector. This keeps all integration-specific
logic behind a single interface so the rest of the platform never
depends on a particular protocol.

Design rules:
  - Connectors are STATELESS. They receive a camera ID and credentials
    each time they are called; they do not hold persistent connections.
  - Connectors never store credentials. They receive a CameraCredential
    object and use it immediately.
  - Connectors always return structured result objects, never raw
    protocol responses.
  - If a real integration is unavailable (no device, no credentials),
    raise NotImplementedError — never silently succeed.
  - Mock connectors are clearly labelled and must only be used in
    development or test environments.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger("beevision.camera_connectors")


# ---------------------------------------------------------------------------
# Result data classes
# ---------------------------------------------------------------------------

@dataclass
class ConnectionTestResult:
    """Result of a camera reachability and credential test."""
    success: bool
    latency_ms: Optional[float] = None
    error: Optional[str] = None
    manufacturer: Optional[str] = None
    model: Optional[str] = None
    firmware_version: Optional[str] = None
    supported_protocols: list[str] = field(default_factory=list)


@dataclass
class StreamProfile:
    """A stream profile advertised by the camera."""
    profile_token: str
    name: str
    width: int
    height: int
    fps: int
    codec: str
    rtsp_url: str
    is_main: bool = True


@dataclass
class StreamInfo:
    """Active stream endpoint details."""
    rtsp_url: str
    width: int
    height: int
    fps: int
    codec: str
    profile_token: str


@dataclass
class CameraCapabilities:
    """
    What the camera can do — determined at connection time.
    Used to populate the Camera record and choose stream profiles.
    """
    has_ptz: bool = False
    has_recording: bool = False
    has_analytics: bool = False
    has_audio: bool = False
    max_resolution: Optional[str] = None
    profiles: list[StreamProfile] = field(default_factory=list)
    onvif_profiles: list[str] = field(default_factory=list)


@dataclass
class HealthCheckResult:
    """Result of a periodic stream health check."""
    is_reachable: bool
    stream_active: bool = False
    resolution: Optional[str] = None
    fps: Optional[int] = None
    packet_loss_pct: Optional[float] = None
    latency_ms: Optional[float] = None
    error: Optional[str] = None


# ---------------------------------------------------------------------------
# Abstract base connector
# ---------------------------------------------------------------------------

class AbstractCameraConnector(ABC):
    """
    Base class for all camera protocol adapters.

    Subclasses must implement all abstract methods.
    They must NOT hold persistent state between calls.
    """

    #: Protocol identifier — must match CameraProtocol choices in cameras/models.py
    protocol: str = ""

    #: Human-readable name for admin/logging
    display_name: str = ""

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if not getattr(cls, "__abstractmethods__", None):
            # Concrete subclass — validate it has set protocol
            if not getattr(cls, "protocol", ""):
                raise TypeError(
                    f"{cls.__name__} must define a non-empty 'protocol' class attribute."
                )

    @abstractmethod
    def test_connection(
        self,
        camera_id: str,
        credential,  # CameraCredential instance
    ) -> ConnectionTestResult:
        """
        Test that the camera is reachable and credentials are valid.
        Does NOT start a stream. Latency is measured in milliseconds.
        Returns a ConnectionTestResult; never raises on expected failures.
        """

    @abstractmethod
    def get_stream_url(
        self,
        camera_id: str,
        credential,
        profile_token: str = "main",
    ) -> Optional[str]:
        """
        Return an RTSP stream URL for the given profile.
        Returns None if the stream cannot be obtained.
        Does not start the stream — only returns the URL.
        """

    @abstractmethod
    def get_capabilities(
        self,
        camera_id: str,
        credential,
    ) -> CameraCapabilities:
        """
        Query camera capabilities (profiles, PTZ, recording).
        Returns CameraCapabilities even on partial failure.
        """

    @abstractmethod
    def health_check(
        self,
        camera_id: str,
        credential,
    ) -> HealthCheckResult:
        """
        Perform a lightweight health check suitable for periodic polling.
        Should complete in < 5 seconds.
        """

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} protocol={self.protocol!r}>"

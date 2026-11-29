"""
BeeVision — Video Service client interface.

The Video Service is an independent process (GStreamer/FFmpeg-based) that
manages RTSP connections, transcoding, and HLS endpoint delivery. Django
communicates with it through this client — never by processing video frames
directly in the web process.

Design:
  - AbstractVideoServiceClient defines the contract.
  - MockVideoServiceClient returns synthetic data for development.
  - ProductionVideoServiceClient calls the real Video Service REST API.
  - The correct implementation is selected by settings.VIDEO_SERVICE_BACKEND.

Frame data, raw RTSP streams, and encoded video NEVER pass through Django.
"""

from __future__ import annotations

import logging
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger("beevision.video.client")


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class StreamStartResult:
    """Returned when the Video Service confirms a stream is starting."""
    success: bool
    stream_session_id: Optional[str] = None
    # Time-limited HLS playlist URL — served by the Video Service, not Django
    stream_url: Optional[str] = None
    error: Optional[str] = None


@dataclass
class StreamStatus:
    """Current state of an active stream session."""
    session_id: str
    state: str              # starting | active | failed | ended
    camera_code: str
    stream_url: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    fps: Optional[int] = None
    bitrate_kbps: Optional[int] = None
    error: Optional[str] = None


@dataclass
class StreamToken:
    """
    A time-limited token granting access to a stream URL.
    Django hands this to the browser; the browser connects directly
    to the Video Service — no video frames pass through Django.
    """
    token: str
    stream_url: str
    expires_at: str         # ISO 8601 UTC
    camera_code: str


# ---------------------------------------------------------------------------
# Abstract interface
# ---------------------------------------------------------------------------

class AbstractVideoServiceClient(ABC):

    @abstractmethod
    def start_stream(
        self,
        camera_code: str,
        rtsp_url: str,
        profile_token: str = "main",
    ) -> StreamStartResult:
        """
        Request the Video Service to open a stream from the given RTSP URL
        and begin transcoding to HLS. Returns a StreamStartResult immediately
        (the stream may still be starting up). Poll get_stream_status() to wait.
        """

    @abstractmethod
    def stop_stream(self, session_id: str) -> bool:
        """
        Request the Video Service to stop a stream session.
        Returns True on success.
        """

    @abstractmethod
    def get_stream_status(self, session_id: str) -> Optional[StreamStatus]:
        """
        Return the current status of a stream session.
        Returns None if the session does not exist on the Video Service.
        """

    @abstractmethod
    def request_stream_token(
        self,
        session_id: str,
        ttl_seconds: int = 900,
    ) -> Optional[StreamToken]:
        """
        Request a time-limited access token for the browser to consume the stream.
        The token is validated by the Video Service, not by Django.
        Returns None if the session is not in the ACTIVE state.
        """


# ---------------------------------------------------------------------------
# Mock implementation
# ---------------------------------------------------------------------------

class MockVideoServiceClient(AbstractVideoServiceClient):
    """
    Mock Video Service client for development and testing.

    Returns synthetic data. No real video is processed or served.
    Stream URLs point to a placeholder — in development this can be
    configured to point to a local HLS test stream.
    """

    MOCK_STREAM_BASE = "http://localhost:8080/hls"

    def start_stream(
        self,
        camera_code: str,
        rtsp_url: str,
        profile_token: str = "main",
    ) -> StreamStartResult:
        session_id = str(uuid.uuid4())
        logger.debug(
            "Mock: stream start requested",
            extra={"camera_code": camera_code, "session_id": session_id},
        )
        return StreamStartResult(
            success=True,
            stream_session_id=session_id,
            stream_url=f"{self.MOCK_STREAM_BASE}/{camera_code}/index.m3u8",
        )

    def stop_stream(self, session_id: str) -> bool:
        logger.debug("Mock: stream stop", extra={"session_id": session_id})
        return True

    def get_stream_status(self, session_id: str) -> Optional[StreamStatus]:
        return StreamStatus(
            session_id=session_id,
            state="active",
            camera_code="mock-camera",
            stream_url=f"{self.MOCK_STREAM_BASE}/mock/index.m3u8",
            width=1920, height=1080, fps=25, bitrate_kbps=2000,
        )

    def request_stream_token(
        self,
        session_id: str,
        ttl_seconds: int = 900,
    ) -> Optional[StreamToken]:
        from django.utils import timezone
        from datetime import timedelta
        expires = (timezone.now() + timedelta(seconds=ttl_seconds)).isoformat()
        return StreamToken(
            token=str(uuid.uuid4()),
            stream_url=f"{self.MOCK_STREAM_BASE}/mock/index.m3u8",
            expires_at=expires,
            camera_code="mock-camera",
        )


# ---------------------------------------------------------------------------
# Production implementation (stub — wired when Video Service is deployed)
# ---------------------------------------------------------------------------

class ProductionVideoServiceClient(AbstractVideoServiceClient):
    """
    HTTP client for the production Video Service REST API.

    Configured via settings:
        VIDEO_SERVICE_BASE_URL  — e.g. http://videoservice:8100
        VIDEO_SERVICE_API_TOKEN — service-to-service auth token
    """

    def __init__(self):
        from django.conf import settings
        self.base_url = getattr(settings, "VIDEO_SERVICE_BASE_URL", "").rstrip("/")
        self.token = getattr(settings, "VIDEO_SERVICE_API_TOKEN", "")
        if not self.base_url:
            raise RuntimeError(
                "VIDEO_SERVICE_BASE_URL is not configured. "
                "Cannot connect to the Video Service."
            )

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _post(self, path: str, payload: dict) -> dict:
        """Make a POST to the Video Service API. Returns parsed JSON."""
        import requests
        resp = requests.post(
            f"{self.base_url}{path}",
            json=payload,
            headers=self._headers(),
            timeout=10,
        )
        resp.raise_for_status()
        return resp.json()

    def _get(self, path: str) -> dict:
        import requests
        resp = requests.get(
            f"{self.base_url}{path}",
            headers=self._headers(),
            timeout=10,
        )
        if resp.status_code == 404:
            return {}
        resp.raise_for_status()
        return resp.json()

    def start_stream(self, camera_code: str, rtsp_url: str, profile_token: str = "main") -> StreamStartResult:
        try:
            data = self._post("/streams/", {
                "camera_code": camera_code,
                "rtsp_url": rtsp_url,
                "profile_token": profile_token,
            })
            return StreamStartResult(
                success=True,
                stream_session_id=data.get("session_id"),
                stream_url=data.get("stream_url"),
            )
        except Exception as exc:
            logger.error("Video Service start_stream failed", extra={"error": str(exc)})
            return StreamStartResult(success=False, error=str(exc))

    def stop_stream(self, session_id: str) -> bool:
        try:
            self._post(f"/streams/{session_id}/stop/", {})
            return True
        except Exception as exc:
            logger.error("Video Service stop_stream failed", extra={"error": str(exc)})
            return False

    def get_stream_status(self, session_id: str) -> Optional[StreamStatus]:
        try:
            data = self._get(f"/streams/{session_id}/")
            if not data:
                return None
            return StreamStatus(
                session_id=session_id,
                state=data.get("state", "unknown"),
                camera_code=data.get("camera_code", ""),
                stream_url=data.get("stream_url"),
                width=data.get("width"),
                height=data.get("height"),
                fps=data.get("fps"),
                bitrate_kbps=data.get("bitrate_kbps"),
            )
        except Exception as exc:
            logger.error("Video Service get_stream_status failed", extra={"error": str(exc)})
            return None

    def request_stream_token(self, session_id: str, ttl_seconds: int = 900) -> Optional[StreamToken]:
        try:
            data = self._post(f"/streams/{session_id}/token/", {"ttl_seconds": ttl_seconds})
            return StreamToken(
                token=data["token"],
                stream_url=data["stream_url"],
                expires_at=data["expires_at"],
                camera_code=data.get("camera_code", ""),
            )
        except Exception as exc:
            logger.error("Video Service request_stream_token failed", extra={"error": str(exc)})
            return None


# ---------------------------------------------------------------------------
# Client factory
# ---------------------------------------------------------------------------

def get_video_service_client() -> AbstractVideoServiceClient:
    """
    Return the configured Video Service client.
    Uses MockVideoServiceClient unless VIDEO_SERVICE_BACKEND=production.
    """
    from django.conf import settings
    backend = getattr(settings, "VIDEO_SERVICE_BACKEND", "mock")
    if backend == "production":
        return ProductionVideoServiceClient()
    return MockVideoServiceClient()

"""
BeeVision — AI Service client interface.

The AI Service is an independent Python process (PyTorch/OpenCV) that
receives video frames from the Video Service and posts detected events
back to Django via the internal ingest API.

This client is used by the AI Service to push events INTO Django.
Django never calls the AI Service directly for inference — the AI
Service is a consumer of the Video Service output.

The client is also used in development to simulate AI event generation.
"""

from __future__ import annotations

import logging
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger("beevision.ai.client")


@dataclass
class DetectionResult:
    """A single detection from an AI model run."""
    task_type: str
    confidence: float
    payload: dict = field(default_factory=dict)
    frame_ref: str = ""
    occurred_at: Optional[datetime] = None

    def __post_init__(self):
        if self.occurred_at is None:
            self.occurred_at = datetime.now(tz=timezone.utc)


class AbstractAIServiceClient(ABC):
    """
    Interface for submitting events to the Django analytics ingest API.
    Used by the AI Service (external process) and mocks.
    """

    @abstractmethod
    def submit_event(
        self,
        camera_id: str,
        configuration_id: str,
        model_identifier: str,
        model_version: str,
        result: DetectionResult,
    ) -> bool:
        """Submit a single detection event. Returns True on success."""

    @abstractmethod
    def submit_batch(
        self,
        camera_id: str,
        configuration_id: str,
        model_identifier: str,
        model_version: str,
        results: list[DetectionResult],
    ) -> dict:
        """Submit a batch of detections. Returns summary dict."""


class MockAIServiceClient(AbstractAIServiceClient):
    """
    Mock AI service client. Submits events directly to the Django
    service layer, bypassing HTTP. Used in development and tests.
    """

    def submit_event(
        self,
        camera_id: str,
        configuration_id: str,
        model_identifier: str,
        model_version: str,
        result: DetectionResult,
    ) -> bool:
        from beevision.apps.video_analytics.services import ingest_event
        event = ingest_event(
            camera_id=camera_id,
            configuration_id=configuration_id,
            model_identifier=model_identifier,
            model_version=model_version,
            task_type=result.task_type,
            confidence=result.confidence,
            occurred_at=result.occurred_at,
            payload=result.payload,
            frame_ref=result.frame_ref,
        )
        return event is not None

    def submit_batch(
        self,
        camera_id: str,
        configuration_id: str,
        model_identifier: str,
        model_version: str,
        results: list[DetectionResult],
    ) -> dict:
        accepted = 0
        discarded = 0
        for result in results:
            ok = self.submit_event(camera_id, configuration_id, model_identifier, model_version, result)
            if ok:
                accepted += 1
            else:
                discarded += 1
        return {"accepted": accepted, "discarded": discarded}


class ProductionAIServiceClient(AbstractAIServiceClient):
    """
    HTTP client for submitting events to the Django ingest API.
    Used by the standalone AI Service process.
    """

    def __init__(self, base_url: str, api_token: str):
        self.base_url = base_url.rstrip("/")
        self.api_token = api_token

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
        }

    def submit_event(
        self,
        camera_id: str,
        configuration_id: str,
        model_identifier: str,
        model_version: str,
        result: DetectionResult,
    ) -> bool:
        import requests
        payload = {
            "camera_id": camera_id,
            "configuration_id": configuration_id,
            "model_identifier": model_identifier,
            "model_version": model_version,
            "task_type": result.task_type,
            "confidence": result.confidence,
            "occurred_at": result.occurred_at.isoformat(),
            "payload": result.payload,
            "frame_ref": result.frame_ref,
        }
        try:
            resp = requests.post(
                f"{self.base_url}/api/analytics/events/ingest/",
                json=payload,
                headers=self._headers(),
                timeout=10,
            )
            return resp.status_code in (200, 201)
        except Exception as exc:
            logger.error("AI event submission failed", extra={"error": str(exc)})
            return False

    def submit_batch(
        self,
        camera_id: str,
        configuration_id: str,
        model_identifier: str,
        model_version: str,
        results: list[DetectionResult],
    ) -> dict:
        import requests
        events = [
            {
                "camera_id": camera_id,
                "configuration_id": configuration_id,
                "model_identifier": model_identifier,
                "model_version": model_version,
                "task_type": r.task_type,
                "confidence": r.confidence,
                "occurred_at": r.occurred_at.isoformat(),
                "payload": r.payload,
                "frame_ref": r.frame_ref,
            }
            for r in results
        ]
        try:
            resp = requests.post(
                f"{self.base_url}/api/analytics/events/ingest/batch/",
                json={"events": events},
                headers=self._headers(),
                timeout=15,
            )
            return resp.json() if resp.ok else {"error": resp.text}
        except Exception as exc:
            logger.error("AI batch submission failed", extra={"error": str(exc)})
            return {"error": str(exc)}

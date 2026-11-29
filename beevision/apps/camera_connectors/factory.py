"""
BeeVision — Camera connector factory.

Returns the correct AbstractCameraConnector subclass for a given camera's
primary protocol. Adding a new connector requires only:
  1. Implement AbstractCameraConnector in a new module.
  2. Register it in the CONNECTOR_REGISTRY below.

No other platform code needs to change.
"""

import logging

from .base import AbstractCameraConnector
from .mock_connector import MockCameraConnector
from .rtsp_connector import RTSPConnector
from .onvif_connector import ONVIFConnector

logger = logging.getLogger("beevision.camera_connectors.factory")

# Protocol → connector class. Add new connectors here.
CONNECTOR_REGISTRY: dict[str, type[AbstractCameraConnector]] = {
    "rtsp":    RTSPConnector,
    "onvif_t": ONVIFConnector,
    "onvif_g": ONVIFConnector,   # same connector handles both profiles
    "mock":    MockCameraConnector,
}


def get_connector(protocol: str) -> AbstractCameraConnector:
    """
    Return an instantiated connector for the given protocol string.

    protocol must match a CameraProtocol value from cameras/models.py.
    Raises ValueError for unknown protocols.
    Logs and re-raises if connector instantiation fails.
    """
    cls = CONNECTOR_REGISTRY.get(protocol)
    if cls is None:
        raise ValueError(
            f"No connector registered for protocol '{protocol}'. "
            f"Known protocols: {list(CONNECTOR_REGISTRY.keys())}"
        )

    try:
        return cls()
    except Exception as exc:
        logger.error(
            "Connector instantiation failed",
            extra={"protocol": protocol, "connector": cls.__name__, "error": str(exc)},
        )
        raise


def get_connector_for_camera(camera) -> AbstractCameraConnector:
    """
    Convenience wrapper: return the connector for a Camera model instance.
    """
    return get_connector(camera.primary_protocol)

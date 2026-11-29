"""
BeeVision — Gateway API URL patterns.
"""

from django.urls import path

from .views import GatewayHeartbeatView, GatewayCameraStatusView, GatewaySyncView

app_name = "gateways"

urlpatterns = [
    path("heartbeat/",      GatewayHeartbeatView.as_view(),      name="heartbeat"),
    path("camera-status/",  GatewayCameraStatusView.as_view(),   name="camera_status"),
    path("sync/",           GatewaySyncView.as_view(),           name="sync"),
]

"""
BeeVision — Dashboard URL patterns.
"""

from django.urls import path

from .views import (
    DashboardHomeView,
    CameraStatusWidget,
    GatewayStatusWidget,
    RecentIncidentsWidget,
    PendingAnalyticsWidget,
)

app_name = "dashboard"

urlpatterns = [
    path("",                                    DashboardHomeView.as_view(),       name="home"),
    path("widgets/camera-status/",              CameraStatusWidget.as_view(),      name="widget_camera_status"),
    path("widgets/gateway-status/",             GatewayStatusWidget.as_view(),     name="widget_gateway_status"),
    path("widgets/recent-incidents/",           RecentIncidentsWidget.as_view(),   name="widget_recent_incidents"),
    path("widgets/pending-analytics/",          PendingAnalyticsWidget.as_view(),  name="widget_pending_analytics"),
]

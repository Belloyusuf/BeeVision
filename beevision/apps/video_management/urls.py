"""
BeeVision — Video management URL patterns.
"""

from django.urls import path

from .views import (
    CameraLiveView,
    CameraWallView,
    CameraWallCellView,
    SaveLayoutView,
    SetDefaultLayoutView,
    RecordingSearchView,
)

app_name = "video_management"

urlpatterns = [
    # Multi-camera wall
    path("live/",                                CameraWallView.as_view(),        name="camera_wall"),
    path("live/cell/<str:code>/",                CameraWallCellView.as_view(),    name="wall_cell"),
    path("live/layouts/save/",                   SaveLayoutView.as_view(),        name="save_layout"),
    path("live/layouts/<uuid:layout_id>/default/", SetDefaultLayoutView.as_view(), name="set_default_layout"),

    # Single camera
    path("cameras/<str:code>/live/",             CameraLiveView.as_view(),        name="camera_live"),
    path("cameras/<str:code>/recordings/",       RecordingSearchView.as_view(),   name="recording_search"),
]

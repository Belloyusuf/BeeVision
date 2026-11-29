"""
BeeVision — Video analytics URL patterns.
"""

from django.urls import path

from .views import (
    PendingEventsView,
    EventDetailView,
    QuickReviewView,
    ModelMonitoringView,
)
from .api import AnalyticsEventIngestView, AnalyticsEventBatchIngestView

app_name = "video_analytics"

urlpatterns = [
    # Operator review
    path("analytics/events/",                 PendingEventsView.as_view(),  name="pending_events"),
    path("analytics/events/<uuid:pk>/",       EventDetailView.as_view(),    name="event_detail"),
    path("analytics/events/<uuid:pk>/quick/", QuickReviewView.as_view(),    name="quick_review"),

    # Model monitoring
    path("analytics/models/",                 ModelMonitoringView.as_view(), name="model_monitoring"),

    # Internal AI Service ingest API
    path("api/analytics/events/ingest/",        AnalyticsEventIngestView.as_view(),      name="ingest"),
    path("api/analytics/events/ingest/batch/",  AnalyticsEventBatchIngestView.as_view(), name="ingest_batch"),
]

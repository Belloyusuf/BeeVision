"""
BeeVision — Infrastructure URL patterns.
"""

from django.urls import path

from .views import HealthCheckView

app_name = "infrastructure"

urlpatterns = [
    path("", HealthCheckView.as_view(), name="health_check"),
]

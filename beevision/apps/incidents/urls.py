from django.urls import path
from .views import IncidentListView, IncidentCreateView, IncidentDetailView, IncidentStatusWidget

app_name = "incidents"

urlpatterns = [
    path("incidents/",                  IncidentListView.as_view(),   name="list"),
    path("incidents/create/",           IncidentCreateView.as_view(), name="create"),
    path("incidents/<uuid:pk>/",        IncidentDetailView.as_view(), name="detail"),
    path("widgets/incidents/status/",   IncidentStatusWidget.as_view(), name="widget_status"),
]

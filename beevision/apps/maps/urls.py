from django.urls import path
from .views import MapView, CameraOverlayAPI, GatewayOverlayAPI, IncidentOverlayAPI, NearbySearchAPI

app_name = "maps"

urlpatterns = [
    path("maps/",                 MapView.as_view(),           name="map"),
    path("api/maps/cameras/",     CameraOverlayAPI.as_view(),  name="api_cameras"),
    path("api/maps/gateways/",    GatewayOverlayAPI.as_view(), name="api_gateways"),
    path("api/maps/incidents/",   IncidentOverlayAPI.as_view(),name="api_incidents"),
    path("api/maps/nearby/",      NearbySearchAPI.as_view(),   name="api_nearby"),
]

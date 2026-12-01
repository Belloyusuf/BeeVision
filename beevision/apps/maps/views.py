"""
BeeVision — Maps views.

Provides JSON overlay APIs consumed by the Leaflet.js map page.
All endpoints require authentication and respect org scope.

IMPORTANT: Camera sightings are displayed as "observed at camera X, time T"
— never as a person's GPS location. The map shows where cameras are,
not where people are.
"""

import json
import logging

from django.http import JsonResponse
from django.views import View

from beevision.apps.accounts.permissions import PermissionRequiredMixin
from .services import (
    get_camera_map_data,
    get_gateway_map_data,
    get_incident_map_data,
    get_cameras_near_point,
)

logger = logging.getLogger("beevision.maps")


class MapView(PermissionRequiredMixin, View):
    """GET /maps/   — renders the main Leaflet map page."""
    required_permission = "view_map"
    template_name = "maps/map.html"

    def get(self, request):
        from django.shortcuts import render
        return render(request, self.template_name)


class CameraOverlayAPI(PermissionRequiredMixin, View):
    """GET /api/maps/cameras/   — GeoJSON-like camera overlay data."""
    required_permission = "view_camera"

    def get(self, request):
        cameras = get_camera_map_data(request.user)
        return JsonResponse({"type": "cameras", "features": cameras})


class GatewayOverlayAPI(PermissionRequiredMixin, View):
    """GET /api/maps/gateways/"""
    required_permission = "view_gateway"

    def get(self, request):
        gateways = get_gateway_map_data(request.user)
        return JsonResponse({"type": "gateways", "features": gateways})


class IncidentOverlayAPI(PermissionRequiredMixin, View):
    """GET /api/maps/incidents/?days=30"""
    required_permission = "view_incident"

    def get(self, request):
        try:
            days = int(request.GET.get("days", 30))
            days = min(max(days, 1), 365)
        except (ValueError, TypeError):
            days = 30
        incidents = get_incident_map_data(request.user, days_back=days)
        return JsonResponse({"type": "incidents", "features": incidents})


class NearbySearchAPI(PermissionRequiredMixin, View):
    """GET /api/maps/nearby/?lat=&lng=&radius_km="""
    required_permission = "view_camera"

    def get(self, request):
        try:
            lat = float(request.GET.get("lat", 0))
            lng = float(request.GET.get("lng", 0))
            radius = float(request.GET.get("radius_km", 1.0))
            radius = min(radius, 50.0)  # cap at 50 km
        except (ValueError, TypeError):
            return JsonResponse({"error": "Invalid coordinates"}, status=400)

        cameras = get_cameras_near_point(lat, lng, radius, request.user)
        return JsonResponse({"cameras": cameras, "count": len(cameras)})

"""
BeeVision — Maps service layer.

Provides PostGIS-backed spatial queries for the map overlay API.
All queries respect the user's org scope.
"""

import logging
from typing import Optional

from beevision.apps.organizations.services import get_accessible_org_ids

logger = logging.getLogger("beevision.maps")


def get_camera_map_data(user) -> list[dict]:
    """
    Return camera overlay data for the map: location, code, status.
    Only returns cameras accessible to the user.
    """
    from beevision.apps.cameras.models import Camera

    org_ids = get_accessible_org_ids(user)
    cameras = (
        Camera.objects
        .filter(is_active=True, organization_id__in=org_ids)
        .exclude(coordinates__isnull=True)
        .select_related("location")
        .values("id", "code", "name", "status", "coordinates", "location__name")
    )

    result = []
    for cam in cameras:
        coords = cam.get("coordinates")
        if coords:
            result.append({
                "id":       str(cam["id"]),
                "code":     cam["code"],
                "name":     cam["name"],
                "status":   cam["status"],
                "location": cam.get("location__name", ""),
                "lng":      coords.x,
                "lat":      coords.y,
            })
    return result


def get_gateway_map_data(user) -> list[dict]:
    """Return gateway overlay data for the map."""
    from beevision.apps.gateways.models import Gateway

    org_ids = get_accessible_org_ids(user)
    gateways = (
        Gateway.objects
        .filter(is_active=True, organization_id__in=org_ids)
        .exclude(coordinates__isnull=True)
        .values("id", "code", "name", "status", "coordinates")
    )

    result = []
    for gw in gateways:
        coords = gw.get("coordinates")
        if coords:
            result.append({
                "id":     str(gw["id"]),
                "code":   gw["code"],
                "name":   gw["name"],
                "status": gw["status"],
                "lng":    coords.x,
                "lat":    coords.y,
            })
    return result


def get_incident_map_data(user, days_back: int = 30) -> list[dict]:
    """Return incident locations for the map (last N days)."""
    from beevision.apps.incidents.models import Incident
    from django.utils import timezone
    from datetime import timedelta

    org_ids = get_accessible_org_ids(user)
    cutoff  = timezone.now() - timedelta(days=days_back)

    incidents = (
        Incident.objects
        .filter(
            organization_id__in=org_ids,
            created_at__gte=cutoff,
        )
        .exclude(coordinates__isnull=True)
        .values("id", "reference", "title", "severity", "status", "coordinates", "occurred_at")
    )

    result = []
    for inc in incidents:
        coords = inc.get("coordinates")
        if coords:
            result.append({
                "id":        str(inc["id"]),
                "reference": inc["reference"],
                "title":     inc["title"],
                "severity":  inc["severity"],
                "status":    inc["status"],
                "occurred_at": inc["occurred_at"].isoformat() if inc["occurred_at"] else "",
                "lng":       coords.x,
                "lat":       coords.y,
            })
    return result


def get_cameras_near_point(lat: float, lng: float, radius_km: float, user) -> list[dict]:
    """
    Return cameras within radius_km of the given point.
    Uses PostGIS ST_DWithin for spatial filtering.
    """
    from beevision.apps.cameras.models import Camera
    from django.contrib.gis.geos import Point
    from django.contrib.gis.measure import Distance

    org_ids = get_accessible_org_ids(user)
    point = Point(lng, lat, srid=4326)

    cameras = (
        Camera.objects
        .filter(
            is_active=True,
            organization_id__in=org_ids,
            coordinates__distance_lte=(point, Distance(km=radius_km)),
        )
        .select_related("location")
    )

    return [
        {
            "id":    str(cam.id),
            "code":  cam.code,
            "name":  cam.name,
            "status": cam.status,
            "lng":   cam.coordinates.x,
            "lat":   cam.coordinates.y,
        }
        for cam in cameras
        if cam.coordinates
    ]

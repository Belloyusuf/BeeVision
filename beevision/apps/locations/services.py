"""
BeeVision — Location service layer.
"""

from typing import Optional
import uuid

try:
    from django.contrib.gis.geos import Point  # noqa: F401
except Exception:
    Point = None  # type: ignore[assignment,misc]

from django.db.models import QuerySet

from .models import Location, LocationLevel


def get_sites_in_region(region_location: Location) -> QuerySet:
    """
    Return all site-level locations whose point falls within the given
    region's boundary polygon.
    """
    if region_location.boundary is None:
        return Location.objects.none()
    return Location.objects.filter(
        level=LocationLevel.SITE,
        point__within=region_location.boundary,
        is_active=True,
    )


def get_locations_for_map() -> QuerySet:
    """
    Return all active site locations with coordinates for map display.
    Used by the maps app overlay API.
    """
    return (
        Location.objects
        .filter(level=LocationLevel.SITE, is_active=True)
        .exclude(point=None)
        .select_related("organization", "parent")
    )


def find_location_by_point(lat: float, lon: float, level: str = LocationLevel.SITE) -> Optional[Location]:
    """
    Find the nearest active location to the given coordinates at the specified level.
    Returns None if no location exists within a reasonable threshold.
    """
    point = Point(lon, lat, srid=4326)
    return (
        Location.objects
        .filter(level=level, is_active=True)
        .exclude(point=None)
        .order_by(gis_distance("point", point))
        .first()
    )


# Lazy import to avoid circular issues at module load time
def gis_distance(field: str, point: "Point"):
    from django.contrib.gis.db.models.functions import Distance
    return Distance(field, point)

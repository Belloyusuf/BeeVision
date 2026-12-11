"""
BeeVision — Locations model.
...
"""

import uuid

try:
    from django.contrib.gis.db import models as gis_models
    PointField = gis_models.PointField
    MultiPolygonField = gis_models.MultiPolygonField
    HAS_GDAL = True
except Exception:
    from django.db import models as gis_models  # type: ignore[assignment]
    # Stub geo fields for environments without GDAL (local dev without PostGIS libs)
    class PointField(gis_models.TextField):  # type: ignore[misc]
        """Stub — replace with gis_models.PointField once GDAL is installed."""
        def __init__(self, *a, srid=4326, geography=False, **kw):
            super().__init__(*a, **kw)

    class MultiPolygonField(gis_models.TextField):  # type: ignore[misc]
        """Stub — replace with gis_models.MultiPolygonField once GDAL is installed."""
        def __init__(self, *a, srid=4326, geography=False, **kw):
            super().__init__(*a, **kw)

    HAS_GDAL = False

from django.db import models
from django.utils.translation import gettext_lazy as _


class LocationLevel(models.TextChoices):
    COUNTRY = "country", _("Country")
    REGION  = "region",  _("Region")
    STATE   = "state",   _("State")
    SITE    = "site",    _("Site")


class Location(models.Model):
    """
    A node in the geographic location hierarchy.

    Geometry is optional — not every imported location will have
    precise boundary data immediately.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="children",
        verbose_name=_("parent location"),
    )
    organization = models.ForeignKey(
        "organizations.Organization",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="locations",
        verbose_name=_("owning organization"),
        help_text=_("The organization responsible for this location."),
    )

    name  = models.CharField(max_length=200, verbose_name=_("name"))
    level = models.CharField(
        max_length=10,
        choices=LocationLevel.choices,
        verbose_name=_("level"),
    )
    code = models.CharField(
        max_length=30,
        blank=True,
        verbose_name=_("code"),
        help_text=_("Optional short identifier, e.g. NG-FC-AREA1."),
    )
    address = models.TextField(
        blank=True,
        verbose_name=_("address"),
        help_text=_("Physical address for site-level locations."),
    )

    # Geographic data — PostGIS fields
    # For country/region/state: boundary polygon
    # For site: a point (coordinates)
    # We use a single PointField for the centroid/site and a separate
    # GeometryField for boundary polygons to keep the model flexible.
    point = PointField(
        null=True,
        blank=True,
        srid=4326,
        verbose_name=_("point coordinates"),
        help_text=_("Centroid or precise site location (WGS84)."),
    )
    boundary = MultiPolygonField(
        null=True,
        blank=True,
        srid=4326,
        verbose_name=_("boundary"),
        help_text=_("Administrative boundary for region/state levels."),
    )

    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("location")
        verbose_name_plural = _("locations")
        ordering = ["level", "name"]
        indexes = [
            models.Index(fields=["level"]),
            models.Index(fields=["parent"]),
            models.Index(fields=["organization"]),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.get_level_display()})"

    def get_ancestors(self) -> list["Location"]:
        """Return ancestor chain root → parent (not including self)."""
        ancestors = []
        current = self.parent
        seen: set = set()
        while current is not None:
            if current.pk in seen:
                break
            seen.add(current.pk)
            ancestors.insert(0, current)
            current = current.parent
        return ancestors

    def get_breadcrumb(self) -> str:
        """Human-readable path: Nigeria > North-West > Kano State > Site A."""
        parts = [a.name for a in self.get_ancestors()] + [self.name]
        return " › ".join(parts)

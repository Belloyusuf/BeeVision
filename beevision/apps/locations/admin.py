"""
BeeVision — Locations admin.
"""

from django.contrib import admin

try:
    from django.contrib.gis.admin import GISModelAdmin
except Exception:
    from django.contrib.admin import ModelAdmin as GISModelAdmin  # type: ignore[assignment]

from .models import Location


@admin.register(Location)
class LocationAdmin(GISModelAdmin):
    list_display   = ("name", "code", "level", "organization", "parent", "is_active")
    list_filter    = ("level", "is_active", "organization")
    search_fields  = ("name", "code", "address")
    ordering       = ("level", "name")
    readonly_fields = ("id", "created_at", "updated_at")
    autocomplete_fields = ("parent", "organization")

    fieldsets = (
        (None, {"fields": (
            "id", "name", "code", "level", "parent", "organization",
            "address", "is_active",
        )}),
        ("Geography", {"fields": ("point", "boundary")}),
        ("Timestamps", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )

    # GISModelAdmin renders a Leaflet map widget for spatial fields
    gis_widget_kwargs = {
        "attrs": {
            "default_lat": 9.0820,     # Nigeria centroid
            "default_lon": 8.6753,
            "default_zoom": 6,
        }
    }

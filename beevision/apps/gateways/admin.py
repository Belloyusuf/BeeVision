"""
BeeVision — Gateways admin.
"""

from django.contrib import admin

try:
    from django.contrib.gis.admin import GISModelAdmin
except Exception:
    from django.contrib.admin import ModelAdmin as GISModelAdmin  # type: ignore[assignment]

from .models import Gateway, GatewaySyncEvent


@admin.register(Gateway)
class GatewayAdmin(GISModelAdmin):
    list_display  = ("code", "name", "status", "organization", "last_heartbeat_at",
                     "firmware_version", "is_active")
    list_filter   = ("status", "is_active", "organization")
    search_fields = ("code", "name")
    ordering      = ("code",)
    readonly_fields = ("id", "api_token_hash", "last_heartbeat_at", "created_at", "updated_at")
    autocomplete_fields = ("organization", "location")

    fieldsets = (
        (None, {"fields": ("id", "code", "name", "organization", "location", "coordinates", "is_active")}),
        ("Status", {"fields": ("status", "last_heartbeat_at", "firmware_version")}),
        ("Security", {"fields": ("api_token_hash",), "description":
            "Token hash is stored; plaintext is never retrievable. Use 'Rotate Token' action to issue a new token."}),
        ("Configuration", {"fields": ("config", "notes")}),
        ("Timestamps", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )

    gis_widget_kwargs = {
        "attrs": {"default_lat": 9.0820, "default_lon": 8.6753, "default_zoom": 6}
    }

    def has_delete_permission(self, request, obj=None):
        return False   # Gateways are disabled, not deleted


@admin.register(GatewaySyncEvent)
class GatewaySyncEventAdmin(admin.ModelAdmin):
    list_display  = ("gateway", "event_type", "occurred_at", "processed", "synced_at")
    list_filter   = ("processed", "event_type")
    search_fields = ("gateway__code", "event_type")
    ordering      = ("-occurred_at",)
    readonly_fields = ("id", "gateway", "event_type", "payload", "occurred_at", "synced_at", "processed")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

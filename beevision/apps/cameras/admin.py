"""
BeeVision — Cameras admin.

Camera credentials are excluded from all admin list/detail views.
Credential management requires the dedicated credential admin, which
is only registered for users with both is_staff and the
view_camera_credentials permission.
"""

from django.contrib import admin

try:
    from django.contrib.gis.admin import GISModelAdmin
except Exception:
    from django.contrib.admin import ModelAdmin as GISModelAdmin  # type: ignore[assignment]

from .models import Camera, CameraCredential, CameraHealthCheck


@admin.register(Camera)
class CameraAdmin(GISModelAdmin):
    list_display = (
        "code", "name", "status", "primary_protocol",
        "organization", "location", "gateway",
        "last_successful_connection", "is_active",
    )
    list_filter  = ("status", "primary_protocol", "organization", "is_active", "recording_capable")
    search_fields = ("code", "name", "serial_number", "manufacturer", "model")
    ordering = ("code",)
    readonly_fields = (
        "id", "created_at", "updated_at",
        "authorized_at", "authorized_by",
        "last_successful_connection",
    )
    autocomplete_fields = ("organization", "location", "gateway")

    fieldsets = (
        ("Identity", {"fields": (
            "id", "code", "name", "manufacturer", "model", "serial_number",
        )}),
        ("Protocol", {"fields": (
            "primary_protocol", "additional_protocols",
        )}),
        ("Location & Assignment", {"fields": (
            "organization", "location", "coordinates", "gateway",
        )}),
        ("Status & Authorization", {"fields": (
            "status", "authorized_at", "authorized_by",
            "authorization_reference", "last_successful_connection",
        )}),
        ("Technical", {"fields": (
            "recording_capable", "install_date", "notes", "is_active",
        )}),
        ("Timestamps", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )

    # Spatial field map defaults centred on Nigeria
    gis_widget_kwargs = {
        "attrs": {"default_lat": 9.0820, "default_lon": 8.6753, "default_zoom": 6}
    }

    def has_delete_permission(self, request, obj=None):
        # Cameras are soft-deleted (is_active=False), never hard-deleted via admin
        return False


class CameraCredentialAdmin(admin.ModelAdmin):
    """
    Credential admin — only shown to staff with view_camera_credentials permission.
    Password field is NEVER displayed; only metadata is shown.
    """
    list_display  = ("camera", "username", "http_port", "updated_by", "updated_at")
    search_fields = ("camera__code", "username")
    readonly_fields = ("camera", "password_encrypted_display", "updated_at")
    exclude = ("password_encrypted",)

    def password_encrypted_display(self, obj):
        return "*** (encrypted — use the credential API to update) ***"
    password_encrypted_display.short_description = "Password"

    def has_view_permission(self, request, obj=None):
        return request.user.has_perm("accounts.view_camera_credentials")

    def has_change_permission(self, request, obj=None):
        return request.user.has_perm("accounts.change_camera_credentials")

    def has_add_permission(self, request):
        return request.user.has_perm("accounts.change_camera_credentials")

    def has_delete_permission(self, request, obj=None):
        return False


# Only register CameraCredentialAdmin if the user has the required permission.
# (Registration is unconditional; the has_*_permission methods enforce access.)
admin.site.register(CameraCredential, CameraCredentialAdmin)


@admin.register(CameraHealthCheck)
class CameraHealthCheckAdmin(admin.ModelAdmin):
    list_display  = ("camera", "checked_at", "is_reachable", "status",
                     "stream_resolution", "fps_reported", "packet_loss_pct")
    list_filter   = ("status", "is_reachable")
    search_fields = ("camera__code",)
    ordering      = ("-checked_at",)
    readonly_fields = ("id", "camera", "checked_at", "is_reachable",
                       "stream_resolution", "fps_reported", "packet_loss_pct",
                       "status", "detail")

    def has_add_permission(self, request):
        return False   # Health checks are created programmatically only

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False   # Deletion handled by retention Celery task

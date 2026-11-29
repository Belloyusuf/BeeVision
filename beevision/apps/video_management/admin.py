"""
BeeVision — Video management admin.
"""

from django.contrib import admin

from .models import CameraLayout, Recording, StreamProfileConfig


@admin.register(StreamProfileConfig)
class StreamProfileConfigAdmin(admin.ModelAdmin):
    list_display  = ("name", "source", "width", "height", "fps", "codec", "bitrate_kbps", "is_active")
    list_filter   = ("source", "codec", "is_active")
    search_fields = ("name",)
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(CameraLayout)
class CameraLayoutAdmin(admin.ModelAdmin):
    list_display  = ("user", "name", "grid", "is_default", "updated_at")
    list_filter   = ("grid", "is_default")
    search_fields = ("user__username", "name")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(Recording)
class RecordingAdmin(admin.ModelAdmin):
    list_display  = ("camera", "started_at", "ended_at", "codec", "resolution", "file_size_bytes")
    list_filter   = ("codec",)
    search_fields = ("camera__code",)
    ordering      = ("-started_at",)
    readonly_fields = ("id", "sha256", "created_at")
    date_hierarchy = "started_at"

    def has_add_permission(self, request):
        return False   # Recordings created by video ingest pipeline only

    def has_change_permission(self, request, obj=None):
        return False

"""
BeeVision — Video ingestion admin.
"""

from django.contrib import admin

from .models import StreamSession, StreamSessionState


@admin.register(StreamSession)
class StreamSessionAdmin(admin.ModelAdmin):
    list_display  = ("camera", "requested_by", "state", "profile_token",
                     "started_at", "ended_at")
    list_filter   = ("state", "profile_token")
    search_fields = ("camera__code", "requested_by__username", "video_service_session_id")
    ordering      = ("-started_at",)
    readonly_fields = [f.name for f in StreamSession._meta.get_fields()
                       if hasattr(f, "name")]
    date_hierarchy = "started_at"

    def has_add_permission(self, request):
        return False   # Sessions created by request_stream() service only

    def has_delete_permission(self, request, obj=None):
        return False   # Session history is audit evidence — never deleted

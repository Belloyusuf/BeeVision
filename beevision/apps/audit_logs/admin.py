"""
BeeVision — Audit Logs admin.
Completely read-only. No add/change/delete allowed from the admin.
"""

from django.contrib import admin

from .models import AuditRecord


@admin.register(AuditRecord)
class AuditRecordAdmin(admin.ModelAdmin):
    list_display  = ("occurred_at", "actor_username", "action", "object_type",
                     "object_repr", "actor_ip", "request_id")
    list_filter   = ("action", "object_type")
    search_fields = ("actor_username", "action", "object_repr", "request_id")
    ordering      = ("-occurred_at",)
    date_hierarchy = "occurred_at"
    readonly_fields = [f.name for f in AuditRecord._meta.get_fields()
                       if hasattr(f, "name")]

    def has_add_permission(self, request):    return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False

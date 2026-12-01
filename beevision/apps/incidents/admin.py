from django.contrib import admin
from .models import Incident, IncidentCamera, IncidentNote, IncidentActivityLog

@admin.register(Incident)
class IncidentAdmin(admin.ModelAdmin):
    list_display  = ("reference", "title", "category", "severity", "status", "assigned_to", "created_at")
    list_filter   = ("status", "category", "severity")
    search_fields = ("reference", "title")
    readonly_fields = ("id", "reference", "created_at", "updated_at", "resolved_at")
    ordering = ("-created_at",)

    def has_delete_permission(self, request, obj=None): return False

@admin.register(IncidentNote)
class IncidentNoteAdmin(admin.ModelAdmin):
    list_display = ("incident", "author", "created_at")
    readonly_fields = [f.name for f in IncidentNote._meta.get_fields() if hasattr(f, "name")]
    def has_add_permission(self, r): return False
    def has_change_permission(self, r, o=None): return False
    def has_delete_permission(self, r, o=None): return False

@admin.register(IncidentActivityLog)
class IncidentActivityLogAdmin(admin.ModelAdmin):
    list_display = ("incident", "actor", "action", "created_at")
    readonly_fields = [f.name for f in IncidentActivityLog._meta.get_fields() if hasattr(f, "name")]
    def has_add_permission(self, r): return False
    def has_change_permission(self, r, o=None): return False
    def has_delete_permission(self, r, o=None): return False

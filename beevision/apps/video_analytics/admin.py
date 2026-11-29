"""
BeeVision — Video analytics admin.
"""

from django.contrib import admin

from .models import AnalyticsConfiguration, AnalyticsEvent, AnalyticsModel


@admin.register(AnalyticsModel)
class AnalyticsModelAdmin(admin.ModelAdmin):
    list_display  = ("identifier", "version", "task_type", "deployment_status", "requires_gpu")
    list_filter   = ("task_type", "deployment_status", "requires_gpu")
    search_fields = ("identifier", "version")
    ordering      = ("identifier", "version")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(AnalyticsConfiguration)
class AnalyticsConfigurationAdmin(admin.ModelAdmin):
    list_display  = ("camera", "model", "confidence_threshold", "is_active", "created_at")
    list_filter   = ("is_active", "model__task_type")
    search_fields = ("camera__code", "model__identifier")
    readonly_fields = ("id", "created_at", "updated_at")
    autocomplete_fields = ("camera",)


@admin.register(AnalyticsEvent)
class AnalyticsEventAdmin(admin.ModelAdmin):
    list_display  = ("camera", "task_type", "confidence", "review_status", "occurred_at", "reviewed_by")
    list_filter   = ("task_type", "review_status")
    search_fields = ("camera__code", "model_identifier")
    ordering      = ("-occurred_at",)
    readonly_fields = [f.name for f in AnalyticsEvent._meta.get_fields() if hasattr(f, "name")]
    date_hierarchy = "occurred_at"

    def has_add_permission(self, request):    return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False

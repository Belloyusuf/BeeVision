from django.contrib import admin
from .models import NotificationRule, Notification

@admin.register(NotificationRule)
class NotificationRuleAdmin(admin.ModelAdmin):
    list_display  = ("name", "event_type", "is_active", "created_at")
    list_filter   = ("event_type", "is_active")
    search_fields = ("name",)
    readonly_fields = ("id", "created_at", "updated_at")

@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display  = ("recipient", "subject", "channel", "event_type", "delivered_at", "read_at")
    list_filter   = ("channel", "event_type")
    search_fields = ("recipient__username", "subject")
    readonly_fields = [f.name for f in Notification._meta.get_fields() if hasattr(f, "name")]
    ordering = ("-created_at",)
    def has_add_permission(self, r): return False
    def has_change_permission(self, r, o=None): return False

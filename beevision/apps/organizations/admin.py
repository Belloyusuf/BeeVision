"""
BeeVision — Organizations admin.
"""

from django.contrib import admin

from .models import Organization


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "org_type", "parent", "is_active", "created_at")
    list_filter = ("org_type", "is_active")
    search_fields = ("name", "code")
    ordering = ("org_type", "name")
    readonly_fields = ("id", "created_at", "updated_at")
    autocomplete_fields = ("parent",)

    fieldsets = (
        (None, {"fields": ("id", "name", "code", "org_type", "parent", "description", "is_active")}),
        ("Timestamps", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )

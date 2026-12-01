from django.contrib import admin
from .models import CameraSighting

@admin.register(CameraSighting)
class CameraSightingAdmin(admin.ModelAdmin):
    list_display  = ("camera", "observed_at", "case", "recorded_by", "created_at")
    list_filter   = ("camera",)
    search_fields = ("camera__code",)
    readonly_fields = ("id", "created_at")
    ordering = ("-observed_at",)

from django.contrib import admin
from .models import EvidenceItem, EvidenceCustodyRecord, EvidenceExport

@admin.register(EvidenceItem)
class EvidenceItemAdmin(admin.ModelAdmin):
    list_display  = ("evidence_code", "media_type", "uploaded_by", "uploaded_at", "file_size_bytes")
    list_filter   = ("media_type", "retention_class")
    search_fields = ("evidence_code", "description")
    readonly_fields = ("id", "evidence_code", "sha256", "storage_key", "uploaded_at")
    ordering = ("-uploaded_at",)
    def has_delete_permission(self, request, obj=None): return False
    def has_change_permission(self, request, obj=None): return False

@admin.register(EvidenceCustodyRecord)
class EvidenceCustodyRecordAdmin(admin.ModelAdmin):
    list_display = ("evidence", "action", "actor", "performed_at", "integrity_verified")
    list_filter  = ("action",)
    readonly_fields = [f.name for f in EvidenceCustodyRecord._meta.get_fields() if hasattr(f, "name")]
    def has_add_permission(self, r): return False
    def has_change_permission(self, r, o=None): return False
    def has_delete_permission(self, r, o=None): return False

@admin.register(EvidenceExport)
class EvidenceExportAdmin(admin.ModelAdmin):
    list_display = ("evidence", "exported_by", "reason", "exported_at")
    readonly_fields = [f.name for f in EvidenceExport._meta.get_fields() if hasattr(f, "name")]
    def has_add_permission(self, r): return False
    def has_change_permission(self, r, o=None): return False
    def has_delete_permission(self, r, o=None): return False

from django.contrib import admin
from .models import InvestigationCase, CaseCamera, CaseNote, CaseApproval, CaseInvestigator

@admin.register(InvestigationCase)
class InvestigationCaseAdmin(admin.ModelAdmin):
    list_display  = ("reference", "title", "status", "lead_investigator", "organization", "created_at")
    list_filter   = ("status",)
    search_fields = ("reference", "title")
    readonly_fields = ("id", "reference", "created_at", "updated_at", "closed_at")
    def has_delete_permission(self, request, obj=None): return False

@admin.register(CaseCamera)
class CaseCameraAdmin(admin.ModelAdmin):
    list_display = ("case", "camera", "start_time", "end_time", "added_by")
    readonly_fields = ("added_at",)

@admin.register(CaseNote)
class CaseNoteAdmin(admin.ModelAdmin):
    list_display = ("case", "author", "created_at")
    readonly_fields = [f.name for f in CaseNote._meta.get_fields() if hasattr(f, "name")]
    def has_add_permission(self, r): return False
    def has_change_permission(self, r, o=None): return False
    def has_delete_permission(self, r, o=None): return False

@admin.register(CaseApproval)
class CaseApprovalAdmin(admin.ModelAdmin):
    list_display = ("case", "approver", "decision", "decided_at")
    readonly_fields = [f.name for f in CaseApproval._meta.get_fields() if hasattr(f, "name")]
    def has_add_permission(self, r): return False
    def has_change_permission(self, r, o=None): return False
    def has_delete_permission(self, r, o=None): return False

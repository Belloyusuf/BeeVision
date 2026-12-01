"""
BeeVision — Evidence views.
"""

import logging

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from beevision.apps.accounts.permissions import PermissionRequiredMixin
from beevision.apps.organizations.services import get_accessible_org_ids

from .models import EvidenceItem, MediaType
from .services import upload_evidence, access_evidence, export_evidence, request_evidence_deletion

logger = logging.getLogger("beevision.evidence.views")


def _scoped_evidence_qs(user):
    org_ids = get_accessible_org_ids(user)
    return EvidenceItem.objects.filter(
        uploaded_by__organization_id__in=org_ids
    ).select_related("uploaded_by", "source_camera", "case", "incident")


class EvidenceListView(PermissionRequiredMixin, View):
    required_permission = "view_evidence"
    template_name = "evidence/evidence_list.html"

    def get(self, request):
        case_id = request.GET.get("case")
        incident_id = request.GET.get("incident")
        qs = _scoped_evidence_qs(request.user).order_by("-uploaded_at")
        if case_id:
            qs = qs.filter(case_id=case_id)
        if incident_id:
            qs = qs.filter(incident_id=incident_id)
        return render(request, self.template_name, {"items": qs[:200], "total": qs.count()})


class EvidenceUploadView(PermissionRequiredMixin, View):
    required_permission = "upload_evidence"
    template_name = "evidence/evidence_upload.html"

    def get(self, request):
        return render(request, self.template_name, {"media_types": MediaType.choices})

    def post(self, request):
        file_obj = request.FILES.get("file")
        if not file_obj:
            messages.error(request, "No file selected.")
            return redirect("evidence:upload")

        item, error = upload_evidence(
            actor=request.user,
            file_obj=file_obj,
            filename=file_obj.name,
            description=request.POST.get("description", ""),
            media_type=request.POST.get("media_type", "other"),
            case_id=request.POST.get("case_id") or None,
            incident_id=request.POST.get("incident_id") or None,
        )
        if error:
            messages.error(request, error)
            return redirect("evidence:upload")

        messages.success(request, f"Evidence {item.evidence_code} uploaded and hashed.")
        return redirect("evidence:detail", pk=item.pk)


class EvidenceDetailView(PermissionRequiredMixin, View):
    required_permission = "view_evidence"
    template_name = "evidence/evidence_detail.html"

    def get(self, request, pk):
        item = get_object_or_404(_scoped_evidence_qs(request.user), pk=pk)
        custody = item.custody_records.order_by("performed_at")
        exports = item.exports.order_by("-exported_at")
        ctx = {
            "item": item,
            "custody": custody,
            "exports": exports,
            "can_export": request.user.has_beevision_permission("export_evidence"),
            "can_delete": request.user.has_beevision_permission("delete_evidence"),
        }
        return render(request, self.template_name, ctx)

    def post(self, request, pk):
        item = get_object_or_404(_scoped_evidence_qs(request.user), pk=pk)
        action = request.POST.get("action")

        if action == "export":
            url, error = export_evidence(item, request.user, request.POST.get("reason", ""))
            if error:
                messages.error(request, error)
            else:
                messages.success(request, f"Export authorized. Download URL generated.")
                return render(request, self.template_name + "#export", {"download_url": url, "item": item})

        elif action == "request_deletion":
            ok, error = request_evidence_deletion(item, request.user, request.POST.get("reason", ""))
            if error:
                messages.error(request, error)
            else:
                messages.success(request, "Deletion request submitted. A second officer must approve.")

        return redirect("evidence:detail", pk=item.pk)

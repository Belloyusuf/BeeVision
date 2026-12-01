"""
BeeVision — Investigation views (minimal — full UI in later iterations).
"""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from beevision.apps.accounts.permissions import PermissionRequiredMixin
from beevision.apps.organizations.services import filter_by_org_scope, get_accessible_org_ids

from .models import CaseStatus, InvestigationCase
from .services import create_case, add_case_note, close_case, approve_case_closure


class CaseListView(PermissionRequiredMixin, View):
    required_permission = "view_case"
    template_name = "investigations/case_list.html"

    def get(self, request):
        from beevision.apps.accounts.permissions import has_role
        org_ids = get_accessible_org_ids(request.user)

        # Investigators only see cases they are assigned to
        from .models import CaseInvestigator
        is_admin = has_role(request.user, "System Administrator", "Security Administrator", "Operations Supervisor")

        if is_admin:
            qs = InvestigationCase.objects.filter(organization_id__in=org_ids)
        else:
            case_ids = CaseInvestigator.objects.filter(
                investigator=request.user
            ).values_list("case_id", flat=True)
            qs = InvestigationCase.objects.filter(pk__in=case_ids)

        qs = qs.select_related("lead_investigator", "organization").order_by("-created_at")
        return render(request, self.template_name, {"cases": qs})


class CaseCreateView(PermissionRequiredMixin, View):
    required_permission = "create_case"
    template_name = "investigations/case_form.html"

    def get(self, request):
        from beevision.apps.organizations.models import Organization
        orgs = filter_by_org_scope(Organization.objects.filter(is_active=True), request.user)
        return render(request, self.template_name, {"organizations": orgs})

    def post(self, request):
        from beevision.apps.organizations.models import Organization
        try:
            org = Organization.objects.get(pk=request.POST.get("organization"))
        except Organization.DoesNotExist:
            messages.error(request, "Invalid organization.")
            return redirect("investigations:create")

        case, error = create_case(
            actor=request.user,
            organization=org,
            title=request.POST.get("title", ""),
            lead_investigator=request.user,
            summary=request.POST.get("summary", ""),
        )
        if error:
            messages.error(request, error)
            return redirect("investigations:create")

        messages.success(request, f"Case {case.reference} created.")
        return redirect("investigations:detail", pk=case.pk)


class CaseDetailView(PermissionRequiredMixin, View):
    required_permission = "view_case"
    template_name = "investigations/case_detail.html"

    def _get_case(self, request, pk):
        from beevision.apps.accounts.permissions import has_role
        from .models import CaseInvestigator

        is_admin = has_role(request.user, "System Administrator", "Security Administrator", "Operations Supervisor")
        if is_admin:
            org_ids = get_accessible_org_ids(request.user)
            return get_object_or_404(InvestigationCase, pk=pk, organization_id__in=org_ids)
        else:
            # Must be an assigned investigator
            case_ids = CaseInvestigator.objects.filter(
                investigator=request.user
            ).values_list("case_id", flat=True)
            return get_object_or_404(InvestigationCase, pk=pk, pk__in=case_ids)

    def get(self, request, pk):
        case = self._get_case(request, pk)
        ctx = {
            "case": case,
            "notes": case.notes.order_by("created_at"),
            "approvals": case.approvals.order_by("-decided_at"),
            "case_cameras": case.case_cameras.select_related("camera").order_by("camera__code"),
            "investigators": case.investigators.all(),
        }
        return render(request, self.template_name, ctx)

    def post(self, request, pk):
        case = self._get_case(request, pk)
        action = request.POST.get("action")

        if action == "add_note":
            _, error = add_case_note(case, request.user, request.POST.get("body", ""))
            if error:
                messages.error(request, error)

        elif action == "submit_closure":
            _, error = close_case(case, request.user, request.POST.get("summary", ""))
            if error:
                messages.error(request, error)
            else:
                messages.success(request, "Case submitted for closure review.")

        elif action == "approve":
            _, error = approve_case_closure(
                case, request.user,
                request.POST.get("decision", "approved"),
                request.POST.get("note", ""),
            )
            if error:
                messages.error(request, error)

        return redirect("investigations:detail", pk=case.pk)

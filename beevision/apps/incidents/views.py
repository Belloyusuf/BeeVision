"""
BeeVision — Incident views.
"""

import logging

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views import View

from beevision.apps.accounts.permissions import PermissionRequiredMixin
from beevision.apps.organizations.services import filter_by_org_scope, get_accessible_org_ids

from .models import Incident, IncidentStatus, IncidentCategory, IncidentSeverity
from .services import (
    create_incident, transition_incident, assign_incident, add_note, link_camera
)

logger = logging.getLogger("beevision.incidents.views")


class IncidentListView(PermissionRequiredMixin, View):
    required_permission = "view_incident"
    template_name = "incidents/incident_list.html"

    def get(self, request):
        org_ids  = get_accessible_org_ids(request.user)
        status_f = request.GET.get("status", "")
        sev_f    = request.GET.get("severity", "")

        qs = (
            Incident.objects
            .filter(organization_id__in=org_ids)
            .select_related("assigned_to", "created_by", "organization")
            .order_by("-created_at")
        )
        if status_f:
            qs = qs.filter(status=status_f)
        if sev_f:
            qs = qs.filter(severity=sev_f)

        ctx = {
            "incidents": qs[:200],
            "total": qs.count(),
            "statuses": IncidentStatus.choices,
            "severities": IncidentSeverity.choices,
            "status_filter": status_f,
            "severity_filter": sev_f,
        }
        return render(request, self.template_name, ctx)


class IncidentCreateView(PermissionRequiredMixin, View):
    required_permission = "add_incident"
    template_name = "incidents/incident_form.html"

    def get(self, request):
        from beevision.apps.organizations.models import Organization
        orgs = filter_by_org_scope(Organization.objects.filter(is_active=True), request.user)
        ctx = {
            "categories": IncidentCategory.choices,
            "severities": IncidentSeverity.choices,
            "organizations": orgs,
        }
        return render(request, self.template_name, ctx)

    def post(self, request):
        from beevision.apps.organizations.models import Organization

        org_id = request.POST.get("organization")
        occurred_str = request.POST.get("occurred_at")
        occurred_at = parse_datetime(occurred_str) if occurred_str else timezone.now()

        try:
            org = Organization.objects.get(pk=org_id)
        except Organization.DoesNotExist:
            messages.error(request, "Invalid organization.")
            return redirect("incidents:create")

        incident, error = create_incident(
            actor=request.user,
            organization=org,
            title=request.POST.get("title", ""),
            description=request.POST.get("description", ""),
            category=request.POST.get("category", "other"),
            severity=request.POST.get("severity", "medium"),
            occurred_at=occurred_at,
        )
        if error:
            messages.error(request, error)
            return redirect("incidents:create")

        messages.success(request, f"Incident {incident.reference} created.")
        return redirect("incidents:detail", pk=incident.pk)


class IncidentDetailView(PermissionRequiredMixin, View):
    required_permission = "view_incident"
    template_name = "incidents/incident_detail.html"

    def get(self, request, pk):
        incident = self._get_incident(request, pk)
        ctx = {
            "incident": incident,
            "notes": incident.notes.order_by("created_at"),
            "activity": incident.activity_log.order_by("created_at"),
            "linked_cameras": incident.cameras.select_related("location"),
            "can_assign": request.user.has_beevision_permission("assign_incident"),
            "can_resolve": request.user.has_beevision_permission("resolve_incident"),
            "can_escalate": request.user.has_beevision_permission("escalate_incident"),
            "valid_transitions": [
                s for s in IncidentStatus.values
                if incident.can_transition_to(s)
            ],
        }
        return render(request, self.template_name, ctx)

    def post(self, request, pk):
        incident = self._get_incident(request, pk)
        action = request.POST.get("action")

        if action == "add_note":
            _, error = add_note(incident, request.user, request.POST.get("body", ""))
            if error:
                messages.error(request, error)

        elif action == "transition":
            new_status = request.POST.get("new_status", "")
            reason = request.POST.get("reason", "")
            _, error = transition_incident(incident, request.user, new_status, reason)
            if error:
                messages.error(request, error)
            else:
                messages.success(request, f"Status updated to {new_status}.")

        elif action == "assign":
            from django.contrib.auth import get_user_model
            User = get_user_model()
            try:
                assignee = User.objects.get(pk=request.POST.get("assignee_id"))
                _, error = assign_incident(incident, request.user, assignee)
                if error:
                    messages.error(request, error)
            except User.DoesNotExist:
                messages.error(request, "User not found.")

        return redirect("incidents:detail", pk=incident.pk)

    def _get_incident(self, request, pk):
        org_ids = get_accessible_org_ids(request.user)
        return get_object_or_404(
            Incident.objects.select_related("assigned_to", "created_by", "organization"),
            pk=pk,
            organization_id__in=org_ids,
        )


class IncidentStatusWidget(PermissionRequiredMixin, View):
    """HTMX widget for the dashboard."""
    required_permission = "view_incident"
    template_name = "incidents/_status_widget.html"

    def get(self, request):
        from .services import get_incident_counts_by_status
        ctx = {
            "counts": get_incident_counts_by_status(request.user),
        }
        return render(request, self.template_name, ctx)

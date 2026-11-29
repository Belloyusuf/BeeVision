"""
BeeVision — Video analytics views.
"""

import logging

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext_lazy as _
from django.views import View

from beevision.apps.accounts.permissions import PermissionRequiredMixin
from beevision.apps.organizations.services import filter_by_org_scope, get_accessible_org_ids

from .models import AnalyticsConfiguration, AnalyticsEvent, AnalyticsModel, ReviewStatus, TaskType
from .services import review_event, get_pending_event_count, get_event_counts_by_task

logger = logging.getLogger("beevision.video_analytics.views")


# ---------------------------------------------------------------------------
# Pending events queue
# ---------------------------------------------------------------------------

class PendingEventsView(PermissionRequiredMixin, View):
    """
    GET /analytics/events/

    Shows all PENDING analytics events scoped to the user's org.
    Supports filtering by task_type and camera.
    """

    required_permission = "view_analytics_event"
    template_name = "video_analytics/pending_events.html"

    def get(self, request):
        from beevision.apps.cameras.models import Camera

        org_ids   = get_accessible_org_ids(request.user)
        task_filter = request.GET.get("task_type", "")
        camera_filter = request.GET.get("camera", "")

        events_qs = (
            AnalyticsEvent.objects
            .filter(review_status=ReviewStatus.PENDING, camera__organization_id__in=org_ids)
            .select_related("camera", "configuration", "configuration__model")
            .order_by("-occurred_at")
        )
        if task_filter:
            events_qs = events_qs.filter(task_type=task_filter)
        if camera_filter:
            events_qs = events_qs.filter(camera__code=camera_filter)

        # Available cameras for filter dropdown
        accessible_cameras = filter_by_org_scope(
            Camera.objects.filter(is_active=True), request.user
        ).order_by("code")[:100]

        ctx = {
            "events": events_qs[:100],  # cap at 100 — pagination in Stage 6+
            "total_pending": events_qs.count(),
            "task_types": TaskType.choices,
            "task_filter": task_filter,
            "camera_filter": camera_filter,
            "accessible_cameras": accessible_cameras,
            "event_counts_by_task": get_event_counts_by_task(request.user),
        }
        return render(request, self.template_name, ctx)


# ---------------------------------------------------------------------------
# Event detail + review
# ---------------------------------------------------------------------------

class EventDetailView(PermissionRequiredMixin, View):
    """
    GET  /analytics/events/<pk>/   — event detail with review form
    POST /analytics/events/<pk>/   — submit review decision
    """

    required_permission = "view_analytics_event"
    template_name = "video_analytics/event_detail.html"

    def get(self, request, pk):
        event = self._get_event(request, pk)
        if event is None:
            messages.error(request, "Event not found or not accessible.")
            return redirect("video_analytics:pending_events")
        return render(request, self.template_name, {"event": event})

    def post(self, request, pk):
        from beevision.apps.accounts.permissions import has_permission
        if not has_permission(request.user, "review_analytics_event"):
            messages.error(request, "You do not have permission to review events.")
            return redirect("video_analytics:pending_events")

        event = self._get_event(request, pk)
        if event is None:
            return redirect("video_analytics:pending_events")

        action    = request.POST.get("action", "")
        note      = request.POST.get("note", "")
        incident_id = request.POST.get("incident_id", "")

        event, error = review_event(event, request.user, action, note, incident_id or None)

        if error:
            messages.error(request, error)
            return render(request, self.template_name, {"event": event})

        action_labels = {
            "confirm": "confirmed", "dismiss": "dismissed", "escalate": "escalated"
        }
        messages.success(request, f"Event {action_labels.get(action, action)}.")

        # HTMX: return a minimal confirmation fragment
        if request.headers.get("HX-Request"):
            return render(request, "video_analytics/_event_reviewed.html", {
                "event": event, "action": action
            })
        return redirect("video_analytics:pending_events")

    def _get_event(self, request, pk):
        org_ids = get_accessible_org_ids(request.user)
        try:
            return (
                AnalyticsEvent.objects
                .select_related("camera", "configuration", "configuration__model", "reviewed_by")
                .get(pk=pk, camera__organization_id__in=org_ids)
            )
        except AnalyticsEvent.DoesNotExist:
            return None


# ---------------------------------------------------------------------------
# HTMX: quick-review from the pending events list
# ---------------------------------------------------------------------------

class QuickReviewView(PermissionRequiredMixin, View):
    """
    POST /analytics/events/<pk>/quick-review/

    HTMX endpoint for confirm/dismiss directly from the event list row.
    Returns the updated row fragment.
    """

    required_permission = "review_analytics_event"

    def post(self, request, pk):
        org_ids = get_accessible_org_ids(request.user)
        try:
            event = AnalyticsEvent.objects.get(pk=pk, camera__organization_id__in=org_ids)
        except AnalyticsEvent.DoesNotExist:
            from django.http import HttpResponse
            return HttpResponse("Not found", status=404)

        action = request.POST.get("action", "")
        event, error = review_event(event, request.user, action)

        return render(request, "video_analytics/_event_row.html", {
            "event": event,
            "review_error": error,
        })


# ---------------------------------------------------------------------------
# Model monitoring
# ---------------------------------------------------------------------------

class ModelMonitoringView(PermissionRequiredMixin, View):
    """
    GET /analytics/models/

    Shows deployed analytics models with 7-day event and review statistics.
    """

    required_permission = "manage_analytics_model"
    template_name = "video_analytics/model_monitoring.html"

    def get(self, request):
        from django.db.models import Count, Q, Avg
        from .models import DeploymentStatus

        models_qs = AnalyticsModel.objects.filter(
            deployment_status__in=[
                DeploymentStatus.REGISTERED,
                DeploymentStatus.STAGING,
                DeploymentStatus.PRODUCTION,
            ]
        ).order_by("deployment_status", "identifier")

        ctx = {"models": models_qs}
        return render(request, self.template_name, ctx)

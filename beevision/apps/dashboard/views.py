"""
BeeVision — Dashboard views.

The dashboard is a role-aware home page. Every role sees the same layout
skeleton but different widgets based on their permissions. Widgets are
loaded independently via HTMX so the page renders fast and each widget
refreshes on its own schedule.

No business logic lives here — views call service functions only.
"""

import logging

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils.decorators import method_decorator
from django.views import View

from beevision.apps.accounts.permissions import has_permission

logger = logging.getLogger("beevision.dashboard")


@method_decorator(login_required, name="dispatch")
class DashboardHomeView(View):
    """
    GET /

    Renders the dashboard shell. Widget data is loaded by HTMX fragments.
    The shell itself returns in one fast DB-free render.
    """

    template_name = "dashboard/home.html"

    def get(self, request):
        user = request.user
        ctx = {
            "show_camera_widget":    has_permission(user, "view_camera"),
            "show_gateway_widget":   has_permission(user, "view_gateway"),
            "show_incident_widget":  has_permission(user, "view_incident"),
            "show_analytics_widget": has_permission(user, "view_analytics_event"),
            "show_audit_widget":     has_permission(user, "view_audit_log"),
            "user_roles":            user.get_roles(),
        }
        return render(request, self.template_name, ctx)


# ---------------------------------------------------------------------------
# HTMX widget endpoints — each returns a small HTML fragment
# ---------------------------------------------------------------------------

@method_decorator(login_required, name="dispatch")
class CameraStatusWidget(View):
    """
    GET /dashboard/widgets/camera-status/

    Returns an HTML fragment with camera counts by status.
    Polled every 30 seconds by HTMX.
    Requires view_camera permission.
    """

    template_name = "dashboard/widgets/camera_status.html"

    def get(self, request):
        if not has_permission(request.user, "view_camera"):
            return render(request, "dashboard/widgets/_permission_denied.html")

        from beevision.apps.cameras.services import get_camera_status_counts
        from beevision.apps.organizations.services import filter_by_org_scope
        from beevision.apps.cameras.models import Camera, CameraStatus
        from beevision.apps.locations.models import Location

        cameras_qs = filter_by_org_scope(Camera.objects.filter(is_active=True), request.user)
        counts = {}
        for status in CameraStatus.values:
            counts[status] = cameras_qs.filter(status=status).count()

        # Per-location active counts for the quick-links
        active_qs = cameras_qs.filter(
            status__in=[CameraStatus.AUTHORIZED, CameraStatus.CONNECTED]
        ).exclude(location__isnull=True)

        location_ids = list(active_qs.values_list("location_id", flat=True).distinct())
        from beevision.apps.locations.models import Location
        locations = Location.objects.filter(pk__in=location_ids, is_active=True).order_by("name")
        location_counts = [
            (loc.code, loc.name, active_qs.filter(location=loc).count())
            for loc in locations
        ]

        ctx = {
            "counts": counts,
            "total": sum(counts.values()),
            "location_counts": location_counts,
        }
        return render(request, self.template_name, ctx)


@method_decorator(login_required, name="dispatch")
class GatewayStatusWidget(View):
    """
    GET /dashboard/widgets/gateway-status/
    Polled every 60 seconds.
    """

    template_name = "dashboard/widgets/gateway_status.html"

    def get(self, request):
        if not has_permission(request.user, "view_gateway"):
            return render(request, "dashboard/widgets/_permission_denied.html")

        from beevision.apps.gateways.services import get_gateway_summary
        from beevision.apps.gateways.models import Gateway
        from beevision.apps.organizations.services import filter_by_org_scope

        gw_qs = filter_by_org_scope(Gateway.objects.filter(is_active=True), request.user)
        from beevision.apps.gateways.models import GatewayStatus
        counts = {s: gw_qs.filter(status=s).count() for s in GatewayStatus.values}

        ctx = {"counts": counts, "total": sum(counts.values())}
        return render(request, self.template_name, ctx)


@method_decorator(login_required, name="dispatch")
class RecentIncidentsWidget(View):
    """
    GET /dashboard/widgets/recent-incidents/
    Shows the 5 most recent open/in-progress incidents in the user's scope.
    Polled every 60 seconds.
    """

    template_name = "dashboard/widgets/recent_incidents.html"

    def get(self, request):
        if not has_permission(request.user, "view_incident"):
            return render(request, "dashboard/widgets/_permission_denied.html")

        # Incidents app model not yet built — return empty stub
        ctx = {"incidents": [], "stub": True}
        return render(request, self.template_name, ctx)


@method_decorator(login_required, name="dispatch")
class PendingAnalyticsWidget(View):
    """
    GET /dashboard/widgets/pending-analytics/
    Shows count of AI analytics events pending human review.
    Polled every 30 seconds.
    """

    template_name = "dashboard/widgets/pending_analytics.html"

    def get(self, request):
        if not has_permission(request.user, "view_analytics_event"):
            return render(request, "dashboard/widgets/_permission_denied.html")

        # Analytics app not yet built — return empty stub
        ctx = {"pending_count": 0, "stub": True}
        return render(request, self.template_name, ctx)

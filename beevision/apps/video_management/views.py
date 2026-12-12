"""
BeeVision — Video management views.

Three view groups:
  1. Camera live view (single player)
  2. Multi-camera wall with location-based filtering
  3. Layout management (save/set default)
  4. Recording search and playback
"""

import logging

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from beevision.apps.accounts.permissions import PermissionRequiredMixin, has_permission
from beevision.apps.cameras.models import Camera, CameraStatus
from beevision.apps.locations.models import Location, LocationLevel
from beevision.apps.organizations.services import filter_by_org_scope
from beevision.apps.video_ingestion.services import (
    end_stream,
    get_active_sessions_for_camera,
    request_stream,
)

from .models import CameraLayout, Recording, StreamProfileConfig
from .services import (
    get_or_create_default_layout,
    save_layout,
    search_recordings,
)

logger = logging.getLogger("beevision.video_management.views")


# ---------------------------------------------------------------------------
# Single camera live view
# ---------------------------------------------------------------------------

class CameraLiveView(PermissionRequiredMixin, View):
    """
    GET  /cameras/<code>/live/   — render player page, start stream
    POST /cameras/<code>/live/   — end stream
    """

    required_permission = "view_stream"
    template_name = "video_management/live_view.html"

    def get(self, request, code):
        camera = get_object_or_404(
            filter_by_org_scope(Camera.objects.filter(is_active=True), request.user),
            code=code,
        )
        profile_token = request.GET.get("profile", "main")
        session, error = request_stream(request, camera, profile_token)
        profiles = StreamProfileConfig.objects.filter(is_active=True)

        ctx = {
            "camera": camera,
            "session": session,
            "stream_error": error,
            "profile_token": profile_token,
            "profiles": profiles,
        }
        return render(request, self.template_name, ctx)

    def post(self, request, code):
        camera = get_object_or_404(
            filter_by_org_scope(Camera.objects.filter(is_active=True), request.user),
            code=code,
        )
        for session in get_active_sessions_for_camera(camera):
            if session.requested_by == request.user:
                end_stream(session, request.user)

        if request.headers.get("HX-Request"):
            return render(request, "video_management/_stream_ended.html", {"camera": camera})
        return redirect("video_management:camera_wall")


# ---------------------------------------------------------------------------
# Multi-camera wall — location-based
# ---------------------------------------------------------------------------

class CameraWallView(PermissionRequiredMixin, View):
    """
    GET /live/

    Renders the camera wall. Supports filtering by:
      - ?location=NG-JI-DUTSE   → cameras at a specific location
      - ?location=all            → all active/connected cameras
      - (no param)               → shows location picker + summary counts
    """

    required_permission = "view_stream"
    template_name = "video_management/camera_wall.html"

    def get(self, request):
        location_code = request.GET.get("location", "")

        # --- Build accessible camera queryset ---
        accessible_cameras = filter_by_org_scope(
            Camera.objects.filter(
                is_active=True,
                status__in=[CameraStatus.AUTHORIZED, CameraStatus.CONNECTED],
            ).select_related("location", "organization"),
            request.user,
        )

        # --- Locations that have at least one accessible camera ---
        location_ids_with_cameras = set(
            accessible_cameras.exclude(location__isnull=True)
            .values_list("location_id", flat=True)
        )
        active_locations = (
            Location.objects
            .filter(pk__in=list(location_ids_with_cameras), is_active=True)
            .order_by("name")
        )

        # --- Filter cameras by selected location ---
        selected_location = None
        cameras_in_view = []

        if location_code == "all":
            cameras_in_view = list(accessible_cameras.order_by("location__name", "code"))
        elif location_code:
            try:
                selected_location = Location.objects.get(code=location_code)
                cameras_in_view = list(
                    accessible_cameras.filter(location__code=location_code).order_by("code")
                )
            except Location.DoesNotExist:
                pass

        # --- Summary counts per location (for the picker) ---
        location_counts = {}
        for loc in active_locations:
            location_counts[loc.code] = accessible_cameras.filter(location=loc).count()

        total_active = accessible_cameras.count()

        ctx = {
            "active_locations":  active_locations,
            "location_counts":   location_counts,
            "total_active":      total_active,
            "selected_location": selected_location,
            "location_code":     location_code,
            "cameras_in_view":   cameras_in_view,
            "grid_classes":      self._grid_classes(len(cameras_in_view)),
            "show_picker":       not location_code,
        }
        return render(request, self.template_name, ctx)

    @staticmethod
    def _grid_classes(count: int) -> str:
        if count <= 1:   return "grid-cols-1"
        if count <= 4:   return "grid-cols-2"
        if count <= 9:   return "grid-cols-3"
        return "grid-cols-4"


# ---------------------------------------------------------------------------
# HTMX: individual camera cell within the wall
# ---------------------------------------------------------------------------

class CameraWallCellView(PermissionRequiredMixin, View):
    """GET /live/cell/<code>/  — HTMX fragment: single camera cell"""

    required_permission = "view_stream"
    template_name = "video_management/_wall_cell.html"

    def get(self, request, code):
        try:
            camera = filter_by_org_scope(
                Camera.objects.filter(is_active=True), request.user
            ).get(code=code)
        except Camera.DoesNotExist:
            return render(request, "video_management/_wall_cell_unavailable.html", {"code": code})

        session, error = request_stream(request, camera)
        return render(request, self.template_name, {
            "camera": camera,
            "session": session,
            "stream_error": error,
        })


# ---------------------------------------------------------------------------
# Layout management
# ---------------------------------------------------------------------------

class SaveLayoutView(PermissionRequiredMixin, View):
    required_permission = "view_stream"

    def post(self, request):
        name        = request.POST.get("name", "My Layout")
        grid        = request.POST.get("grid", "2x2")
        camera_ids  = request.POST.getlist("cameras")
        make_default = request.POST.get("make_default", "true") == "true"

        layout, error = save_layout(request.user, name, grid, camera_ids, make_default)
        if error:
            messages.error(request, error)
        else:
            messages.success(request, f"Layout '{name}' saved.")

        if request.headers.get("HX-Request"):
            from django.http import HttpResponse
            status = 400 if error else 200
            return HttpResponse(
                f'<div class="text-sm text-{"red" if error else "green"}-400">'
                f'{"Error: " + error if error else "Layout saved."}</div>',
                status=status,
            )
        return redirect("video_management:camera_wall")


class SetDefaultLayoutView(PermissionRequiredMixin, View):
    required_permission = "view_stream"

    def post(self, request, layout_id):
        layout = get_object_or_404(CameraLayout, pk=layout_id, user=request.user)
        layout.set_as_default()
        messages.success(request, f"'{layout.name}' is now your default layout.")
        return redirect("video_management:camera_wall")


# ---------------------------------------------------------------------------
# Recording search
# ---------------------------------------------------------------------------

class RecordingSearchView(PermissionRequiredMixin, View):
    required_permission = "view_stream"
    template_name = "video_management/recording_search.html"

    def get(self, request, code):
        camera = get_object_or_404(
            filter_by_org_scope(Camera.objects.filter(is_active=True), request.user),
            code=code,
        )
        start_str = request.GET.get("start")
        end_str   = request.GET.get("end")

        from django.utils.dateparse import parse_datetime
        start = parse_datetime(start_str) if start_str else None
        end   = parse_datetime(end_str) if end_str else None

        recordings = search_recordings(camera, start, end) if (start or end) else None

        ctx = {
            "camera": camera,
            "recordings": recordings,
            "start": start_str or "",
            "end": end_str or "",
        }
        if request.headers.get("HX-Request"):
            return render(request, "video_management/_recording_results.html", ctx)
        return render(request, self.template_name, ctx)


import logging

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.decorators import method_decorator
from django.views import View

from beevision.apps.accounts.permissions import PermissionRequiredMixin, has_permission
from beevision.apps.cameras.models import Camera
from beevision.apps.organizations.services import filter_by_org_scope
from beevision.apps.video_ingestion.services import (
    end_stream,
    get_active_sessions_for_camera,
    request_stream,
)

from .models import CameraLayout, Recording, StreamProfileConfig
from .services import (
    get_or_create_default_layout,
    save_layout,
    search_recordings,
)

logger = logging.getLogger("beevision.video_management.views")


# ---------------------------------------------------------------------------
# Single camera live view
# ---------------------------------------------------------------------------

class CameraLiveView(PermissionRequiredMixin, View):
    """
    GET  /cameras/<code>/live/   — render player page, start stream
    POST /cameras/<code>/live/   — end stream (HTMX or form submit)

    The player receives a time-limited HLS URL from the stream session.
    No video data passes through this view.
    """

    required_permission = "view_stream"
    template_name = "video_management/live_view.html"

    def get(self, request, code):
        camera = get_object_or_404(
            filter_by_org_scope(Camera.objects.filter(is_active=True), request.user),
            code=code,
        )
        profile_token = request.GET.get("profile", "main")

        # Attempt to start a stream session
        session, error = request_stream(request, camera, profile_token)

        # Fetch stream profiles available for this camera
        profiles = StreamProfileConfig.objects.filter(is_active=True)

        ctx = {
            "camera": camera,
            "session": session,
            "stream_error": error,
            "profile_token": profile_token,
            "profiles": profiles,
        }
        return render(request, self.template_name, ctx)

    def post(self, request, code):
        """End an active stream session."""
        camera = get_object_or_404(
            filter_by_org_scope(Camera.objects.filter(is_active=True), request.user),
            code=code,
        )
        for session in get_active_sessions_for_camera(camera):
            if session.requested_by == request.user:
                end_stream(session, request.user)

        # HTMX partial or full redirect
        if request.headers.get("HX-Request"):
            return render(request, "video_management/_stream_ended.html", {"camera": camera})
        return redirect("video_management:camera_wall")


# ---------------------------------------------------------------------------
# Multi-camera wall
# ---------------------------------------------------------------------------

class CameraWallView(PermissionRequiredMixin, View):
    """
    GET  /live/   — render the multi-camera wall using the user's default layout
    """

    required_permission = "view_stream"
    template_name = "video_management/camera_wall.html"

    def get(self, request):
        layout = get_or_create_default_layout(request.user)

        # Resolve camera UUIDs in the layout to Camera objects (preserve order)
        cameras_in_layout = []
        for slot_id in layout.cameras:
            if slot_id:
                try:
                    cam = filter_by_org_scope(Camera.objects.filter(is_active=True), request.user).get(pk=slot_id)
                    cameras_in_layout.append(cam)
                except Camera.DoesNotExist:
                    cameras_in_layout.append(None)  # slot becomes empty
            else:
                cameras_in_layout.append(None)

        # Available cameras for the layout editor
        available_cameras = (
            filter_by_org_scope(Camera.objects.filter(is_active=True), request.user)
            .select_related("location", "organization")
            .order_by("code")[:200]
        )

        # Saved layouts for the picker
        saved_layouts = CameraLayout.objects.filter(user=request.user).order_by("-is_default", "name")

        ctx = {
            "layout": layout,
            "cameras_in_layout": cameras_in_layout,
            "available_cameras": available_cameras,
            "saved_layouts": saved_layouts,
            "grid_classes": self._grid_classes(layout.grid),
        }
        return render(request, self.template_name, ctx)

    @staticmethod
    def _grid_classes(grid: str) -> str:
        mapping = {
            "1x1": "grid-cols-1",
            "2x2": "grid-cols-2",
            "2x3": "grid-cols-2",
            "3x3": "grid-cols-3",
            "4x4": "grid-cols-4",
        }
        return mapping.get(grid, "grid-cols-2")


# ---------------------------------------------------------------------------
# HTMX: individual camera cell within the wall
# ---------------------------------------------------------------------------

class CameraWallCellView(PermissionRequiredMixin, View):
    """
    GET /live/cell/<code>/   — HTMX fragment: single camera cell with player

    This endpoint is called by each grid cell via hx-get.
    Returns just the player HTML, not the full wall page.
    """

    required_permission = "view_stream"
    template_name = "video_management/_wall_cell.html"

    def get(self, request, code):
        try:
            camera = filter_by_org_scope(
                Camera.objects.filter(is_active=True), request.user
            ).get(code=code)
        except Camera.DoesNotExist:
            return render(request, "video_management/_wall_cell_unavailable.html", {"code": code})

        session, error = request_stream(request, camera)
        return render(request, self.template_name, {
            "camera": camera,
            "session": session,
            "stream_error": error,
        })


# ---------------------------------------------------------------------------
# Layout management
# ---------------------------------------------------------------------------

class SaveLayoutView(PermissionRequiredMixin, View):
    """
    POST /live/layouts/save/   — Save the current camera wall configuration
    """

    required_permission = "view_stream"

    def post(self, request):
        name        = request.POST.get("name", "My Layout")
        grid        = request.POST.get("grid", "2x2")
        camera_ids  = request.POST.getlist("cameras")
        make_default = request.POST.get("make_default", "true") == "true"

        layout, error = save_layout(request.user, name, grid, camera_ids, make_default)
        if error:
            messages.error(request, error)
        else:
            messages.success(request, f"Layout '{name}' saved.")

        if request.headers.get("HX-Request"):
            from django.http import HttpResponse
            status = 400 if error else 200
            return HttpResponse(
                f'<div class="text-sm text-{"red" if error else "green"}-400">'
                f'{"Error: " + error if error else "Layout saved."}</div>',
                status=status,
            )
        return redirect("video_management:camera_wall")


class SetDefaultLayoutView(PermissionRequiredMixin, View):
    """
    POST /live/layouts/<layout_id>/default/   — Make a layout the default
    """

    required_permission = "view_stream"

    def post(self, request, layout_id):
        layout = get_object_or_404(CameraLayout, pk=layout_id, user=request.user)
        layout.set_as_default()
        messages.success(request, f"'{layout.name}' is now your default layout.")
        return redirect("video_management:camera_wall")


# ---------------------------------------------------------------------------
# Recording search and playback
# ---------------------------------------------------------------------------

class RecordingSearchView(PermissionRequiredMixin, View):
    """
    GET  /cameras/<code>/recordings/?start=...&end=...
    """

    required_permission = "view_stream"
    template_name = "video_management/recording_search.html"

    def get(self, request, code):
        camera = get_object_or_404(
            filter_by_org_scope(Camera.objects.filter(is_active=True), request.user),
            code=code,
        )
        start_str = request.GET.get("start")
        end_str   = request.GET.get("end")

        from django.utils.dateparse import parse_datetime
        start = parse_datetime(start_str) if start_str else None
        end   = parse_datetime(end_str) if end_str else None

        recordings = search_recordings(camera, start, end) if (start or end) else None

        ctx = {
            "camera": camera,
            "recordings": recordings,
            "start": start_str or "",
            "end": end_str or "",
        }

        # HTMX partial return
        if request.headers.get("HX-Request"):
            return render(request, "video_management/_recording_results.html", ctx)
        return render(request, self.template_name, ctx)

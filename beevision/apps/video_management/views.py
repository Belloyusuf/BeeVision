"""
BeeVision — Video management views.

Three view groups:
  1. Camera live view (single player)
  2. Multi-camera wall (layout-based)
  3. Layout management (save/set default)
  4. Recording search and playback
"""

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

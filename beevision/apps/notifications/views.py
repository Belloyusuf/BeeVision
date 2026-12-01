"""
BeeVision — Notification views (in-app inbox + mark-read API).
"""

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils.decorators import method_decorator
from django.views import View

from .models import Notification
from .services import get_unread_count, get_recent_notifications, mark_notification_read, mark_all_read


@method_decorator(login_required, name="dispatch")
class NotificationInboxView(View):
    template_name = "notifications/inbox.html"

    def get(self, request):
        notifications = get_recent_notifications(request.user, limit=50)
        unread = get_unread_count(request.user)
        return render(request, self.template_name, {
            "notifications": notifications,
            "unread_count": unread,
        })


@method_decorator(login_required, name="dispatch")
class MarkReadView(View):
    """POST /notifications/<pk>/read/  — mark a single notification read."""

    def post(self, request, pk):
        notif = get_object_or_404(Notification, pk=pk, recipient=request.user)
        mark_notification_read(notif, request.user)
        return JsonResponse({"status": "ok"})


@method_decorator(login_required, name="dispatch")
class MarkAllReadView(View):
    """POST /notifications/read-all/  — mark all in-app notifications read."""

    def post(self, request):
        count = mark_all_read(request.user)
        return JsonResponse({"status": "ok", "marked": count})


@method_decorator(login_required, name="dispatch")
class UnreadCountView(View):
    """GET /api/notifications/unread-count/  — HTMX polling for bell icon."""

    def get(self, request):
        count = get_unread_count(request.user)
        return JsonResponse({"unread": count})

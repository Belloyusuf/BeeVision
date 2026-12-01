from django.urls import path
from .views import NotificationInboxView, MarkReadView, MarkAllReadView, UnreadCountView

app_name = "notifications"

urlpatterns = [
    path("notifications/",                          NotificationInboxView.as_view(), name="inbox"),
    path("notifications/<uuid:pk>/read/",           MarkReadView.as_view(),          name="mark_read"),
    path("notifications/read-all/",                 MarkAllReadView.as_view(),       name="mark_all_read"),
    path("api/notifications/unread-count/",         UnreadCountView.as_view(),       name="unread_count"),
]

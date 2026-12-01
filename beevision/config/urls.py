"""
BeeVision — Root URL Configuration
"""

from django.contrib import admin
from django.urls import include, path
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    # Django admin — restricted to is_staff
    path("admin/", admin.site.urls),

    # Prometheus metrics — internal; Nginx should block external access
    path("", include("django_prometheus.urls")),

    # Health check
    path("health/", include("beevision.apps.infrastructure.urls")),

    # Application URLs
    path("",          include("beevision.apps.dashboard.urls")),
    path("accounts/", include("beevision.apps.accounts.urls")),
    path("gateways/", include("beevision.apps.gateways.urls")),
    path("",          include("beevision.apps.video_management.urls")),
    path("",          include("beevision.apps.video_analytics.urls")),
    path("",          include("beevision.apps.incidents.urls")),
    path("",          include("beevision.apps.investigations.urls")),
    path("",          include("beevision.apps.evidence.urls")),
    path("",          include("beevision.apps.maps.urls")),
    path("",          include("beevision.apps.notifications.urls")),
    # path("cameras/", include("beevision.apps.cameras.urls")),
    # path("api/", include("beevision.config.api_urls")),
]

# Debug toolbar — development only
if settings.DEBUG:
    try:
        import debug_toolbar
        urlpatterns = [path("__debug__/", include(debug_toolbar.urls))] + urlpatterns
    except ImportError:
        pass

# Serve media files in development (Nginx handles this in production)
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

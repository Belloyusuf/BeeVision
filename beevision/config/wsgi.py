"""
BeeVision — WSGI entry point.
Used by Gunicorn for synchronous HTTP serving.
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "beevision.config.settings.production")

application = get_wsgi_application()

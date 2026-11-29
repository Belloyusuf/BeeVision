"""
BeeVision Django project package.
Ensures the Celery app is loaded when Django starts.
"""

from beevision.config.celery import app as celery_app

__all__ = ("celery_app",)

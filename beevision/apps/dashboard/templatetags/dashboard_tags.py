"""
BeeVision — Shared template tags (registered under dashboard app).
"""

from django import template

register = template.Library()


@register.filter
def get_item(dictionary, key):
    """Look up a dictionary value by a variable key."""
    if isinstance(dictionary, dict):
        return dictionary.get(key, 0)
    return 0

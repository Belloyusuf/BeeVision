"""
BeeVision — Video management template tags and filters.
"""

from django import template

register = template.Library()


@register.filter
def get_item(dictionary, key):
    """
    Look up a dictionary value by a variable key in templates.

    Usage: {{ my_dict|get_item:variable_key }}
    Example: {{ location_counts|get_item:loc.code }}
    """
    if isinstance(dictionary, dict):
        return dictionary.get(key, 0)
    return 0

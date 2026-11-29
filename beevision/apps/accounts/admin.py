"""
BeeVision — Accounts admin registration.
"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.translation import gettext_lazy as _

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = (
        "username", "email", "get_full_name", "is_active",
        "mfa_enabled", "is_locked", "is_service_account", "is_staff",
    )
    list_filter = ("is_active", "is_staff", "mfa_enabled", "is_service_account")
    search_fields = ("username", "email", "first_name", "last_name")
    ordering = ("username",)
    readonly_fields = (
        "id", "created_at", "updated_at", "last_login",
        "last_login_ip", "failed_login_count", "locked_until",
    )

    fieldsets = BaseUserAdmin.fieldsets + (
        (_("BeeVision"), {
            "fields": (
                "organization",
                "mfa_enabled",
                "is_service_account",
                "failed_login_count",
                "locked_until",
                "password_changed_at",
                "last_login_ip",
            ),
        }),
    )

    # Credential fields are never shown as plaintext — handled by BaseUserAdmin

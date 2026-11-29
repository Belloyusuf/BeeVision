"""
BeeVision — Accounts models.

Defines the custom User model. All other models that need a FK to User
should use settings.AUTH_USER_MODEL, not import this directly.
"""

import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _


class User(AbstractUser):
    """
    BeeVision platform user.

    Extends Django's AbstractUser with:
    - UUID primary key (non-sequential, non-guessable)
    - Organization scoping
    - MFA state tracking
    - Login security fields (failure count, lockout)
    - Service account flag for internal service tokens
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    # FK to Organization — set via migration 0003 once organizations app exists.
    organization = models.ForeignKey(
        "organizations.Organization",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="users",
        verbose_name=_("organization"),
        help_text=_("The organization this user belongs to."),
    )

    # MFA
    mfa_enabled = models.BooleanField(
        default=False,
        help_text=_("Whether TOTP MFA is active for this account."),
    )

    # Login security
    failed_login_count = models.PositiveSmallIntegerField(
        default=0,
        help_text=_("Consecutive failed login attempts since last success."),
    )
    locked_until = models.DateTimeField(
        null=True,
        blank=True,
        help_text=_("Account is locked until this UTC datetime. Null means unlocked."),
    )
    password_changed_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text=_("When the user last changed their password."),
    )
    last_login_ip = models.GenericIPAddressField(
        null=True,
        blank=True,
        help_text=_("IP address of the last successful login."),
    )

    # Service accounts are used by internal services (video, AI).
    # They cannot log in through the normal login UI.
    is_service_account = models.BooleanField(
        default=False,
        help_text=_("Service accounts are used by internal platform services only."),
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("user")
        verbose_name_plural = _("users")
        ordering = ["username"]

    def __str__(self) -> str:
        return self.get_full_name() or self.username

    @property
    def is_locked(self) -> bool:
        """Returns True if the account is currently locked."""
        from django.utils import timezone
        if self.locked_until is None:
            return False
        return self.locked_until > timezone.now()

    def increment_failed_login(self) -> None:
        """Increment the failure counter; caller decides when to lock."""
        self.failed_login_count += 1
        self.save(update_fields=["failed_login_count", "updated_at"])

    def reset_failed_login(self) -> None:
        """Clear the failure counter after a successful login."""
        if self.failed_login_count != 0:
            self.failed_login_count = 0
            self.locked_until = None
            self.save(update_fields=["failed_login_count", "locked_until", "updated_at"])

    def get_roles(self) -> list[str]:
        """Return the names of all roles (groups) assigned to this user."""
        return list(self.groups.values_list("name", flat=True))

    def has_beevision_permission(self, codename: str) -> bool:
        """
        Check a BeeVision-specific permission codename.
        Shortcut for has_perm('accounts.<codename>').
        """
        if self.is_active and self.is_superuser:
            return True
        return self.has_perm(f"accounts.{codename}")

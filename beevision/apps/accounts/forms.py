"""
BeeVision — Accounts forms.
"""

from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import AuthenticationForm
from django.utils.translation import gettext_lazy as _


class BeeVisionLoginForm(AuthenticationForm):
    """
    Login form with styled widgets and clear error messages.
    Actual lockout/throttle logic lives in the authentication service,
    not in the form, so the form stays testable in isolation.
    """

    username = forms.CharField(
        label=_("Username"),
        max_length=150,
        widget=forms.TextInput(
            attrs={
                "class": "form-input",
                "placeholder": "Username",
                "autocomplete": "username",
                "autofocus": True,
            }
        ),
    )
    password = forms.CharField(
        label=_("Password"),
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-input",
                "placeholder": "Password",
                "autocomplete": "current-password",
            }
        ),
    )

    error_messages = {
        "invalid_login": _(
            "Invalid username or password. "
            "Please check your credentials and try again."
        ),
        "inactive": _("This account has been deactivated."),
        "locked": _(
            "This account has been temporarily locked due to multiple failed "
            "login attempts. Please try again later or contact your administrator."
        ),
    }

    def confirm_login_allowed(self, user):
        """
        Reject locked accounts before Django's standard inactive check.
        """
        if user.is_locked:
            raise forms.ValidationError(
                self.error_messages["locked"],
                code="locked",
            )
        super().confirm_login_allowed(user)


class PasswordChangeForm(forms.Form):
    """Authenticated password change form."""

    current_password = forms.CharField(
        label=_("Current password"),
        strip=False,
        widget=forms.PasswordInput(
            attrs={"class": "form-input", "autocomplete": "current-password"}
        ),
    )
    new_password = forms.CharField(
        label=_("New password"),
        strip=False,
        widget=forms.PasswordInput(
            attrs={"class": "form-input", "autocomplete": "new-password"}
        ),
        help_text=_(
            "Minimum 12 characters. Must not be a commonly used password."
        ),
    )
    confirm_password = forms.CharField(
        label=_("Confirm new password"),
        strip=False,
        widget=forms.PasswordInput(
            attrs={"class": "form-input", "autocomplete": "new-password"}
        ),
    )

    def clean(self):
        cleaned = super().clean()
        new = cleaned.get("new_password")
        confirm = cleaned.get("confirm_password")
        if new and confirm and new != confirm:
            raise forms.ValidationError(
                _("The two password fields did not match."),
                code="password_mismatch",
            )
        return cleaned

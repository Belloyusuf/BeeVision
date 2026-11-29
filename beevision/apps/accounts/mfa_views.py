"""
BeeVision — MFA views.

Three flows:
  1. Setup   — authenticated user enables TOTP for the first time
  2. Verify  — post-login step for users who have MFA enabled
  3. Disable — authenticated user disables MFA after password confirmation
"""

import logging

from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model, login as django_login
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils.decorators import method_decorator
from django.utils.translation import gettext_lazy as _
from django.views import View

from .mfa_service import (
    begin_mfa_setup,
    confirm_mfa_setup,
    disable_mfa,
    generate_backup_codes,
    get_provisioning_uri,
    verify_mfa_token,
)

logger = logging.getLogger("beevision.accounts.mfa")
User = get_user_model()


# ---------------------------------------------------------------------------
# Forms
# ---------------------------------------------------------------------------

class TOTPTokenForm(forms.Form):
    token = forms.CharField(
        label=_("Verification code"),
        max_length=8,
        min_length=6,
        widget=forms.TextInput(attrs={
            "class": "form-input text-center tracking-widest text-xl font-mono",
            "placeholder": "000000",
            "autocomplete": "one-time-code",
            "inputmode": "numeric",
            "autofocus": True,
        }),
    )

    def clean_token(self):
        return self.cleaned_data["token"].strip().replace(" ", "")


class MFADisableForm(forms.Form):
    password = forms.CharField(
        label=_("Confirm your password to disable MFA"),
        strip=False,
        widget=forms.PasswordInput(attrs={
            "class": "form-input",
            "autocomplete": "current-password",
        }),
    )


# ---------------------------------------------------------------------------
# MFA Setup — requires login; user must not already have MFA enabled
# ---------------------------------------------------------------------------

@method_decorator(login_required, name="dispatch")
class MFASetupView(View):
    """
    GET  /accounts/mfa/setup/   — show QR code
    POST /accounts/mfa/setup/   — confirm first token
    """

    template_name = "accounts/mfa_setup.html"

    def get(self, request):
        if request.user.mfa_enabled:
            messages.info(request, _("MFA is already enabled on your account."))
            return redirect("accounts:profile")

        device = begin_mfa_setup(request.user)
        provisioning_uri = get_provisioning_uri(device, request.user)
        form = TOTPTokenForm()
        return render(request, self.template_name, {
            "form": form,
            "provisioning_uri": provisioning_uri,
            "secret_key": device.key,  # shown as fallback for manual entry
        })

    def post(self, request):
        if request.user.mfa_enabled:
            return redirect("accounts:profile")

        form = TOTPTokenForm(request.POST)
        if not form.is_valid():
            device = begin_mfa_setup(request.user)
            return render(request, self.template_name, {
                "form": form,
                "provisioning_uri": get_provisioning_uri(device, request.user),
                "secret_key": device.key,
            }, status=400)

        success, error = confirm_mfa_setup(request.user, form.cleaned_data["token"])
        if not success:
            messages.error(request, error)
            device = begin_mfa_setup(request.user)
            return render(request, self.template_name, {
                "form": form,
                "provisioning_uri": get_provisioning_uri(device, request.user),
                "secret_key": device.key,
            }, status=400)

        # Generate backup codes and show them once
        backup_codes = generate_backup_codes(request.user)
        messages.success(request, _("MFA has been enabled on your account."))
        return render(request, "accounts/mfa_backup_codes.html", {
            "backup_codes": backup_codes,
        })


# ---------------------------------------------------------------------------
# MFA Verify — post-login step (user is not yet fully authenticated)
# ---------------------------------------------------------------------------

class MFAVerifyView(View):
    """
    GET  /accounts/mfa/verify/  — show token input
    POST /accounts/mfa/verify/  — verify token and complete login
    """

    template_name = "accounts/mfa_verify.html"

    def get(self, request):
        if not request.session.get("_mfa_user_id"):
            return redirect("accounts:login")
        return render(request, self.template_name, {"form": TOTPTokenForm()})

    def post(self, request):
        user_id = request.session.get("_mfa_user_id")
        if not user_id:
            return redirect("accounts:login")

        try:
            user = User.objects.get(pk=user_id)
        except User.DoesNotExist:
            del request.session["_mfa_user_id"]
            return redirect("accounts:login")

        form = TOTPTokenForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, {"form": form}, status=400)

        if not verify_mfa_token(user, form.cleaned_data["token"]):
            messages.error(request, _("Invalid verification code. Please try again."))
            return render(request, self.template_name, {"form": form}, status=401)

        # Token valid — complete the login
        del request.session["_mfa_user_id"]
        django_login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        logger.info("MFA login completed", extra={"user_id": str(user.pk)})

        next_url = request.session.pop("_mfa_next", "/")
        return redirect(next_url)


# ---------------------------------------------------------------------------
# MFA Disable — requires login + password confirmation
# ---------------------------------------------------------------------------

@method_decorator(login_required, name="dispatch")
class MFADisableView(View):
    """
    GET  /accounts/mfa/disable/  — confirm disable
    POST /accounts/mfa/disable/  — process disable
    """

    template_name = "accounts/mfa_disable.html"

    def get(self, request):
        if not request.user.mfa_enabled:
            messages.info(request, _("MFA is not enabled on your account."))
            return redirect("accounts:profile")
        return render(request, self.template_name, {"form": MFADisableForm()})

    def post(self, request):
        form = MFADisableForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, {"form": form}, status=400)

        success, error = disable_mfa(request.user, form.cleaned_data["password"])
        if not success:
            messages.error(request, error)
            return render(request, self.template_name, {"form": form}, status=400)

        messages.success(request, _("MFA has been disabled on your account."))
        return redirect("accounts:profile")

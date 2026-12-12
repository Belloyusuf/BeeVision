"""
BeeVision — Accounts views.

Thin views that delegate all business logic to services.
No authentication logic lives here.
"""

import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.decorators.http import require_http_methods
from django.utils.decorators import method_decorator

from .forms import BeeVisionLoginForm, PasswordChangeForm
from .services import attempt_login, logout_user, change_password

logger = logging.getLogger("beevision.accounts")


class LoginView(View):
    """
    GET  /accounts/login/   — render login form
    POST /accounts/login/   — authenticate and redirect
    """

    template_name = "accounts/login.html"

    def get(self, request):
        if request.user.is_authenticated:
            return redirect(self._get_next(request))
        form = BeeVisionLoginForm(request)
        return render(request, self.template_name, {"form": form})

    def post(self, request):
        form = BeeVisionLoginForm(request, data=request.POST)

        if not form.is_valid():
            return render(request, self.template_name, {"form": form}, status=400)

        username = form.cleaned_data["username"]
        password = form.cleaned_data["password"]

        user, error = attempt_login(request, username, password)

        if error == "locked":
            messages.error(request, _(
                "This account is temporarily locked due to multiple failed login "
                "attempts. Please try again later or contact your administrator."
            ))
            return render(request, self.template_name, {"form": form}, status=403)

        if error in ("invalid", "inactive"):
            messages.error(request, _("Invalid username or password."))
            return render(request, self.template_name, {"form": form}, status=401)

        # MFA check — only redirect to verification if MFA is both enabled on
        # the account AND required by the platform configuration.
        from django.conf import settings as django_settings
        mfa_required = getattr(django_settings, "BEEVISION_MFA_REQUIRED", True)
        if mfa_required and user.mfa_enabled:
            request.session["_mfa_user_id"] = str(user.pk)
            # Log out the just-logged-in user; re-login happens after MFA
            from django.contrib.auth import logout as django_logout
            django_logout(request)
            return redirect("accounts:mfa_verify")

        return redirect(self._get_next(request))

    @staticmethod
    def _get_next(request) -> str:
        next_url = request.GET.get("next") or request.POST.get("next", "")
        # Only allow relative URLs to prevent open redirect
        if next_url and next_url.startswith("/") and not next_url.startswith("//"):
            return next_url
        return "/"


@method_decorator(login_required, name="dispatch")
class LogoutView(View):
    """POST /accounts/logout/ — log out and redirect to login."""

    def post(self, request):
        logout_user(request)
        messages.success(request, _("You have been signed out."))
        return redirect("accounts:login")

    # GET logout is intentionally not supported (CSRF protection)
    def get(self, request):
        return redirect("accounts:login")


@method_decorator(login_required, name="dispatch")
class PasswordChangeView(View):
    """
    GET  /accounts/password/change/   — render form
    POST /accounts/password/change/   — process change
    """

    template_name = "accounts/password_change.html"

    def get(self, request):
        form = PasswordChangeForm()
        return render(request, self.template_name, {"form": form})

    def post(self, request):
        form = PasswordChangeForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, {"form": form}, status=400)

        success, error_msg = change_password(
            request.user,
            form.cleaned_data["current_password"],
            form.cleaned_data["new_password"],
        )

        if not success:
            messages.error(request, error_msg)
            return render(request, self.template_name, {"form": form}, status=400)

        messages.success(request, _("Your password has been changed successfully."))
        return redirect("accounts:password_change")


@method_decorator(login_required, name="dispatch")
class ProfileView(View):
    """GET /accounts/profile/ — user profile overview."""

    template_name = "accounts/profile.html"

    def get(self, request):
        return render(request, self.template_name, {"user": request.user})

"""
BeeVision — Accounts URL patterns.
"""

from django.urls import path

from . import views
from .mfa_views import MFASetupView, MFAVerifyView, MFADisableView

app_name = "accounts"

urlpatterns = [
    # Authentication
    path("login/",           views.LoginView.as_view(),          name="login"),
    path("logout/",          views.LogoutView.as_view(),         name="logout"),

    # Password management
    path("password/change/", views.PasswordChangeView.as_view(), name="password_change"),

    # Profile
    path("profile/",         views.ProfileView.as_view(),        name="profile"),

    # MFA
    path("mfa/setup/",       MFASetupView.as_view(),             name="mfa_setup"),
    path("mfa/verify/",      MFAVerifyView.as_view(),            name="mfa_verify"),
    path("mfa/disable/",     MFADisableView.as_view(),           name="mfa_disable"),
]

"""
BeeVision — MFA service.

Wraps django-otp's TOTP device management. All MFA business logic
lives here; views remain thin.

django-otp stores the TOTP secret in TOTPDevice.key (hex). We never
expose the raw key to the UI — only the provisioning URI (for QR codes)
and the device confirmation state.
"""

import logging
from typing import Optional

from django.contrib.auth import get_user_model
from django.utils.translation import gettext_lazy as _
from django_otp.plugins.otp_totp.models import TOTPDevice
from django_otp.plugins.otp_static.models import StaticDevice, StaticToken

logger = logging.getLogger("beevision.accounts.mfa")

User = get_user_model()

# How many single-use backup codes to generate
BACKUP_CODE_COUNT = 8


# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

def begin_mfa_setup(user: User) -> TOTPDevice:
    """
    Create an unconfirmed TOTP device for the user.

    If an unconfirmed device already exists (e.g. user refreshed the
    setup page) it is returned as-is so the QR code stays stable.
    Returns the TOTPDevice (not yet confirmed).
    """
    existing = TOTPDevice.objects.filter(user=user, confirmed=False).first()
    if existing:
        return existing

    device = TOTPDevice.objects.create(
        user=user,
        name="BeeVision Authenticator",
        confirmed=False,
    )
    logger.info("MFA setup started", extra={"user_id": str(user.pk)})
    return device


def confirm_mfa_setup(user: User, otp_token: str) -> tuple[bool, str]:
    """
    Confirm MFA setup by verifying the first TOTP token.

    Returns (True, "") on success.
    Returns (False, error_message) on failure.
    """
    device = TOTPDevice.objects.filter(user=user, confirmed=False).first()
    if not device:
        return False, "No pending MFA setup found. Please start the setup again."

    if not device.verify_token(otp_token):
        logger.warning("MFA setup confirmation failed", extra={"user_id": str(user.pk)})
        return False, "Invalid verification code. Please try again."

    device.confirmed = True
    device.save(update_fields=["confirmed"])

    user.mfa_enabled = True
    user.save(update_fields=["mfa_enabled", "updated_at"])

    logger.info("MFA setup confirmed", extra={"user_id": str(user.pk)})
    return True, ""


def generate_backup_codes(user: User) -> list[str]:
    """
    Generate static one-time backup codes for the user.

    Deletes any existing backup codes first. Backup codes are shown
    to the user exactly once; they cannot be retrieved afterwards.
    """
    # Delete old static device if it exists
    StaticDevice.objects.filter(user=user, name="backup").delete()

    device = StaticDevice.objects.create(user=user, name="backup", confirmed=True)
    codes = []
    for _ in range(BACKUP_CODE_COUNT):
        token = StaticToken.random_token()
        StaticToken.objects.create(device=device, token=token)
        codes.append(token)

    logger.info(
        "MFA backup codes generated",
        extra={"user_id": str(user.pk), "count": BACKUP_CODE_COUNT},
    )
    return codes


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------

def verify_mfa_token(user: User, otp_token: str) -> bool:
    """
    Verify a TOTP token (or backup code) for a user during login.

    Checks confirmed TOTP devices first, then static backup codes.
    Returns True if any device verifies the token.
    """
    otp_token = otp_token.strip().replace(" ", "")

    for device in TOTPDevice.objects.filter(user=user, confirmed=True):
        if device.verify_token(otp_token):
            logger.info("MFA token verified (TOTP)", extra={"user_id": str(user.pk)})
            return True

    for device in StaticDevice.objects.filter(user=user, confirmed=True):
        if device.verify_token(otp_token):
            logger.info(
                "MFA token verified (backup code)",
                extra={"user_id": str(user.pk)},
            )
            return True

    logger.warning("MFA verification failed", extra={"user_id": str(user.pk)})
    return False


# ---------------------------------------------------------------------------
# Disable
# ---------------------------------------------------------------------------

def disable_mfa(user: User, password: str) -> tuple[bool, str]:
    """
    Disable MFA after verifying the user's password.

    Requires password confirmation so an attacker who steals a session
    cannot silently remove MFA protection.
    """
    if not user.check_password(password):
        return False, "Incorrect password. MFA has not been disabled."

    TOTPDevice.objects.filter(user=user).delete()
    StaticDevice.objects.filter(user=user, name="backup").delete()

    user.mfa_enabled = False
    user.save(update_fields=["mfa_enabled", "updated_at"])

    logger.info("MFA disabled", extra={"user_id": str(user.pk)})
    return True, ""


# ---------------------------------------------------------------------------
# Provisioning URI helper
# ---------------------------------------------------------------------------

def get_provisioning_uri(device: TOTPDevice, user: User) -> str:
    """Return the otpauth:// URI for QR code generation."""
    return device.config_url

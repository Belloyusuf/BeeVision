"""
BeeVision — Gateway token authentication for DRF.

Gateways authenticate using a Bearer token in the Authorization header.
The token is verified against the stored SHA-256 hash — no plaintext stored.

Usage in a DRF view:
    authentication_classes = [GatewayTokenAuthentication]
    permission_classes = [IsAuthenticated]
"""

import logging

from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

from .models import Gateway

logger = logging.getLogger("beevision.gateways.auth")


class GatewayTokenAuthentication(BaseAuthentication):
    """
    Authenticate a request from a regional gateway.

    Header format:
        Authorization: GatewayToken <gateway_code>:<plaintext_token>

    On success, sets request.user to None and request.auth to the Gateway instance.
    """

    keyword = "GatewayToken"

    def authenticate(self, request):
        auth_header = request.META.get("HTTP_AUTHORIZATION", "")
        if not auth_header.startswith(f"{self.keyword} "):
            return None  # Not a gateway auth attempt — let other authenticators try

        token_value = auth_header[len(self.keyword) + 1:].strip()

        try:
            gateway_code, plaintext_token = token_value.split(":", 1)
        except ValueError:
            raise AuthenticationFailed(
                "Invalid Authorization header format. "
                "Expected: GatewayToken <gateway_code>:<token>"
            )

        try:
            gateway = Gateway.objects.get(code=gateway_code, is_active=True)
        except Gateway.DoesNotExist:
            # Constant-time failure — don't reveal whether the code exists
            raise AuthenticationFailed("Invalid gateway credentials.")

        if not gateway.verify_token(plaintext_token):
            logger.warning(
                "Gateway authentication failed — invalid token",
                extra={"gateway_code": gateway_code},
            )
            raise AuthenticationFailed("Invalid gateway credentials.")

        logger.debug(
            "Gateway authenticated",
            extra={"gateway_id": str(gateway.pk), "code": gateway_code},
        )
        # Return (user=None, auth=gateway) — views use request.auth to get the gateway
        return (None, gateway)

    def authenticate_header(self, request):
        return self.keyword

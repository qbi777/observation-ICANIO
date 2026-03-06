"""
pulse_app/controller/auth_controller.py

Thin HTTP layer for authentication endpoints.
All errors propagate via AppException to custom_exception_handler.
"""
import logging

from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny

from pulse_app.serializers.auth_serializers import LoginSerializer
from pulse_app.serializers.sso_serializers import GoogleSSOSerializer
from pulse_app.service.auth_service import AuthService
from pulse_app.service.sso_service import SSOService
from pulse_app.utils.exception_handler import (
    AppException,
    success_response,
    validation_error_response,
)

logger = logging.getLogger(__name__)


# ── Login ─────────────────────────────────────────────────────────────────────

@extend_schema(
    summary="Login",
    description="Authenticate with email and password. Returns JWT access and refresh tokens.",
    request=LoginSerializer,
    tags=["Auth"],
)
@api_view(["POST"])
@permission_classes([AllowAny])
def login(request):
    """Login user and generate JWT tokens."""
    logger.info("login attempt for user=%s", request.data.get("email", "unknown"))
    return AuthService.login(request)


# ── Google SSO Login ──────────────────────────────────────────────────────────

@extend_schema(
    summary="Google SSO Login",
    description="Exchange a Google authorization code for JWT tokens.",
    request=GoogleSSOSerializer,
    tags=["Auth"],
)
@api_view(["POST"])
@permission_classes([AllowAny])
def google_sso_login(request):
    """
    POST /auth/sso/google
    Body: { "authCode": "<google_authorization_code>", "redirectUri": "<redirect_uri>" }
    """
    serializer = GoogleSSOSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("google_sso_login attempt")
    return SSOService.google_login(
        request,
        serializer.validated_data["authCode"],
        serializer.validated_data["redirectUri"],
    )

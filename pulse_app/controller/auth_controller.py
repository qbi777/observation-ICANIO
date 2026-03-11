"""
pulse_app/controller/auth_controller.py

Thin HTTP layer for authentication endpoints.
Pattern: validate serializer → call service → return success_response
All errors propagate via AppException to custom_exception_handler.
"""
import logging
from pulse_app.serializers.auth_serializers import (
    LoginSerializer,
    ForgotPasswordSerializer,
    VerifyOTPSerializer,   
    ResetPasswordSerializer,   
)
from pulse_app.service.user_service import forgot_password, reset_password ,verify_otp# new
from pulse_app.constants.auth_codes import AuthCodes  

from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny

from pulse_app.constants.auth_codes import AuthCodes
from pulse_app.serializers.auth_serializers import LoginSerializer
from pulse_app.serializers.sso_serializers import GoogleSSOSerializer
from pulse_app.service.auth_service import AuthService
from pulse_app.service.sso_service import SSOService
from pulse_app.utils.exception_handler import success_response, validation_error_response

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
    serializer = LoginSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("login attempt for user=%s", serializer.validated_data.get("email"))
    data = AuthService.login(
        serializer.validated_data["email"],
        serializer.validated_data["password"],
        request,
    )
    return success_response(AuthCodes.Success.LOGIN_COMPLETED_SUCCESSFULLY, data=data)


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
    serializer = GoogleSSOSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("google_sso_login attempt")
    data = SSOService.google_login(
        serializer.validated_data["authCode"],
        serializer.validated_data["redirectUri"],
    )
    return success_response(AuthCodes.Success.LOGIN_COMPLETED_SUCCESSFULLY, data=data)


# ── Forgot Password — Step 1: Send OTP ───────────────────────

@extend_schema(
    summary="Forgot Password - Send OTP",
    description="Validates email format, checks DB, sends 6-digit OTP to email.",
    request=ForgotPasswordSerializer,
    tags=["Auth"],
)
@api_view(["POST"])
@permission_classes([AllowAny])
def forgot_password_api(request):
    serializer = ForgotPasswordSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)  # catches bad email format

    logger.info("forgot_password_api called for email=%s", serializer.validated_data["email"])
    data = forgot_password(serializer.validated_data["email"])
    return success_response(AuthCodes.Success.OTP_SENT_SUCCESSFULLY, data)


# ── Forgot Password — Step 2: Verify OTP ─────────────────────

@extend_schema(
    summary="Forgot Password - Verify OTP",
    description="Verify the OTP sent to email. Returns reset_token for password reset step.",
    request=VerifyOTPSerializer,
    tags=["Auth"],
)
@api_view(["POST"])
@permission_classes([AllowAny])
def verify_otp_api(request):
    serializer = VerifyOTPSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("verify_otp_api called for email=%s", serializer.validated_data["email"])
    verify_otp(
        serializer.validated_data["email"],
        serializer.validated_data["otp"],
    )
    return success_response(AuthCodes.Success.OTP_VERIFIED_SUCCESSFULLY)


# ── Forgot Password — Step 3: Reset Password ─────────────────

@extend_schema(
    summary="Forgot Password - Reset Password",
    description="Submit email and new password after OTP verification.",
    request=ResetPasswordSerializer,
    tags=["Auth"],
)
@api_view(["POST"])
@permission_classes([AllowAny])
def reset_password_api(request):
    serializer = ResetPasswordSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("reset_password_api called for email=%s", serializer.validated_data["email"])
    reset_password(
        serializer.validated_data["email"],
        serializer.validated_data["password"],
    )
    return success_response(AuthCodes.Success.PASSWORD_RESET_SUCCESSFULLY)
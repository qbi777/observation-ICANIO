"""
pulse_app/controller/auth_controller.py
"""
import logging

from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny

from pulse_app.constants.auth_codes import AuthCodes
from pulse_app.serializers.auth_serializers import (
    LoginSerializer,
    ForgotPasswordSerializer,
    VerifyOTPSerializer,
    ResetPasswordSerializer,
    RefreshTokenSerializer,
)
from pulse_app.serializers.sso_serializers import GoogleSSOSerializer
from pulse_app.service.auth_service import AuthService
from pulse_app.service.sso_service import SSOService
from pulse_app.service.user_service import (
    forgot_password,
    resend_otp,
    verify_otp,
    reset_password,
)
from pulse_app.utils.exception_handler import (
    success_response,
    validation_error_response,
    AppException,
)

logger = logging.getLogger(__name__)


@extend_schema(summary="Login", request=LoginSerializer, tags=["Auth"])
@api_view(["POST"])
@permission_classes([AllowAny])
def login(request):
    serializer = LoginSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)
    data = AuthService.login(
        serializer.validated_data["email"],
        serializer.validated_data["password"],
        request,
    )
    return success_response(AuthCodes.Success.LOGIN_COMPLETED_SUCCESSFULLY, data=data)


@extend_schema(summary="Google SSO Login", request=GoogleSSOSerializer, tags=["Auth"])
@api_view(["POST"])
@permission_classes([AllowAny])
def google_sso_login(request):
    serializer = GoogleSSOSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)
    data = SSOService.google_login(
        serializer.validated_data["authCode"],
        serializer.validated_data["redirectUri"],
    )
    return success_response(AuthCodes.Success.LOGIN_COMPLETED_SUCCESSFULLY, data=data)


@extend_schema(summary="Refresh Token", request=RefreshTokenSerializer, tags=["Auth"])
@api_view(["POST"])
@permission_classes([AllowAny])
def refresh_token(request):
    serializer = RefreshTokenSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)
    data = AuthService.refresh_access_token(serializer.validated_data["refresh_token"])
    return success_response(AuthCodes.Success.TOKEN_REFRESHED_SUCCESSFULLY, data=data)


@extend_schema(
    summary="Forgot Password - Send OTP",
    description=(
        "Checks email in DB. If found, sends 6-digit OTP valid for 5 minutes. "
        "Requires X-OTP-Auth-Key header."
    ),
    request=ForgotPasswordSerializer,
    tags=["Auth"],
)
@api_view(["POST"])
@permission_classes([AllowAny])
def forgot_password_api(request):
    serializer = ForgotPasswordSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    email = serializer.validated_data["email"]
    logger.info("forgot_password called for email=%s", email)
    data = forgot_password(email=email, request=request)
    return success_response(AuthCodes.Success.OTP_SENT_SUCCESSFULLY, data=data)


@extend_schema(
    summary="Resend OTP",
    description=(
        "Resend OTP. Allowed only after 1 minute from last send. "
        "New OTP valid for 5 minutes from resend time. "
        "Requires X-OTP-Auth-Key header."
    ),
    request=ForgotPasswordSerializer,
    tags=["Auth"],
)
@api_view(["POST"])
@permission_classes([AllowAny])
def resend_otp_api(request):
    serializer = ForgotPasswordSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    email = serializer.validated_data["email"]
    logger.info("resend_otp called for email=%s", email)
    data = resend_otp(email=email, request=request)
    return success_response(AuthCodes.Success.OTP_RESENT_SUCCESSFULLY, data=data)


@extend_schema(
    summary="Verify OTP",
    description=(
        "Verify the 6-digit OTP. OTP is deleted from DB on success. "
        "Requires X-OTP-Auth-Key header."
    ),
    request=VerifyOTPSerializer,
    tags=["Auth"],
)
@api_view(["POST"])
@permission_classes([AllowAny])
def verify_otp_api(request):
    serializer = VerifyOTPSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("verify_otp called for email=%s", request.data.get("email"))
    verify_otp(
        email=serializer.validated_data["email"],
        otp=serializer.validated_data["otp"],
        request=request,
    )
    return success_response(AuthCodes.Success.OTP_VERIFIED_SUCCESSFULLY)


@extend_schema(
    summary="Reset Password",
    description=(
        "Reset password after OTP verification. "
        "Requires X-OTP-Auth-Key header."
    ),
    request=ResetPasswordSerializer,
    tags=["Auth"],
)
@api_view(["POST"])
@permission_classes([AllowAny])
def reset_password_api(request):
    serializer = ResetPasswordSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("reset_password called for email=%s", request.data.get("email"))
    reset_password(
        email=serializer.validated_data["email"],
        new_password=serializer.validated_data["password"],
        request=request,
    )
    return success_response(AuthCodes.Success.PASSWORD_RESET_SUCCESSFULLY)
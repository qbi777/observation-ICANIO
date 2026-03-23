"""
pulse_app/service/auth_service.py

Authentication business logic.
Returns plain dicts — never builds HTTP responses.
Raises AppException on any business-rule failure.
"""
import logging

from django.contrib.auth import authenticate, get_user_model

from pulse_app.constants.auth_codes import AuthCodes
from pulse_app.utils.exception_handler import AppException
from pulse_app.utils.jwt_utils import JWTTokenUtils

import jwt
from django.conf import settings

logger = logging.getLogger(__name__)
User = get_user_model()


class AuthService:

    @staticmethod
    def login(email: str, password: str, request) -> dict:
        logger.info("login attempt for email=%s", email)

        try:
            user = User.objects.select_related("role", "organization").get(email=email)
        except User.DoesNotExist:
            logger.warning("login failed — user not found: %s", email)
            raise AppException(AuthCodes.Validation.INVALID_CREDENTIALS)

        authenticated_user = authenticate(request, email=email, password=password)
        if not authenticated_user:
            logger.warning("login failed — invalid credentials: %s", email)
            raise AppException(AuthCodes.Validation.INVALID_CREDENTIALS)

        if not authenticated_user.is_active:
            logger.warning("login failed — account disabled: %s", email)
            raise AppException(AuthCodes.Validation.ACCOUNT_DISABLED)

        tokens = JWTTokenUtils.generate_tokens_for_user(authenticated_user)
        logger.info("login success for email=%s", email)

        return {
            "user_id":         str(authenticated_user.id),
            "first_name":      authenticated_user.first_name,
            "last_name":       authenticated_user.last_name,
            "organisation_id": str(authenticated_user.organization.id)
                            if authenticated_user.organization else None,
            "role_id":         str(authenticated_user.role.id)
                            if authenticated_user.role else None,
            "role_name":       authenticated_user.role.name
                            if authenticated_user.role else None,
            "is_first_login":  authenticated_user.is_firstlogin,
            "access_token":    tokens["access"],
            "refresh_token":   tokens["refresh"],
        }
    @staticmethod
    def refresh_access_token(refresh_token: str) -> dict:

        logger.info("refresh token validation started")

        try:
            payload = jwt.decode(
                refresh_token,
                settings.SECRET_KEY,
                algorithms=["HS256"]
            )

        except jwt.ExpiredSignatureError:
            logger.warning("refresh token expired")
            raise AppException(AuthCodes.Validation.TOKEN_EXPIRED)

        except jwt.InvalidTokenError:
            logger.warning("invalid refresh token")
            raise AppException(AuthCodes.Validation.INVALID_TOKEN)

        user_id = payload.get("user_id")

        try:
            user = User.objects.select_related("role", "organization").get(id=user_id)
        except User.DoesNotExist:
            raise AppException(AuthCodes.NotFound.USER_NOT_FOUND)

        if not user.is_active:
            raise AppException(AuthCodes.Validation.ACCOUNT_DISABLED)

        tokens = JWTTokenUtils.generate_tokens_for_user(user)

        logger.info("new access token generated for user=%s", user.email)

        return {
            "access_token": tokens["access"]
        }
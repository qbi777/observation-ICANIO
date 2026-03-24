"""
pulse_app/service/sso_service.py

Google SSO business logic.
Returns plain dicts — never builds HTTP responses.
Raises AppException on any failure — never returns an HTTP response.
redirect_uri is validated by GoogleSSOSerializer before this service is called.
"""
import logging
import traceback

import requests
from django.conf import settings
from django.contrib.auth import get_user_model
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

from pulse_app.constants.auth_codes import AuthCodes
from pulse_app.utils.exception_handler import AppException
from pulse_app.utils.jwt_utils import JWTTokenUtils

logger = logging.getLogger(__name__)
User = get_user_model()


class SSOService:

    @staticmethod
    def _get_user_for_sso(email: str):
        try:
            user = User.objects.select_related("role", "organization").get(email=email)
        except User.DoesNotExist:
            raise AppException(AuthCodes.NotFound.USER_NOT_FOUND)

        if not user.is_active:
            raise AppException(AuthCodes.Validation.ACCOUNT_DISABLED)

        return user

    @staticmethod
    def _build_token_payload(user) -> dict:
        tokens = JWTTokenUtils.generate_tokens_for_user(user)
        return {
            "user_id":         str(user.id),
            "first_name":      user.first_name,
            "last_name":       user.last_name,
            "organisation_id": str(user.organization.id) if user.organization else None,
            "role_id":         str(user.role.id)         if user.role         else None,
            "role_name":       user.role.name            if user.role         else None,
            "is_first_login":  user.is_firstlogin,
            "access_token":    tokens["access"],
            "refresh_token":   tokens["refresh"],
        }

    @staticmethod
    def google_login(auth_code: str, redirect_uri: str) -> dict:
        """
        Exchange Google auth code for tokens, verify the ID token,
        look up the user, and return a token payload dict.
        redirect_uri is already validated by GoogleSSOSerializer.
        Raises AppException on any failure.
        """
        logger.info("google_login started")

        try:
            token_response = requests.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code":          auth_code,
                    "client_id":     settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "redirect_uri":  redirect_uri,
                    "grant_type":    "authorization_code",
                },
                timeout=10,
            )
        except Exception:
            logger.error("google token exchange network error\n%s", traceback.format_exc())
            raise AppException(AuthCodes.Validation.LOGIN_FAILED)

        if token_response.status_code != 200:
            logger.error("google token exchange failed: %s", token_response.text)
            raise AppException(AuthCodes.Validation.INVALID_CREDENTIALS)

        token_data    = token_response.json()
        id_token_str  = token_data.get("id_token")

        if not id_token_str:
            logger.warning("id_token missing in google token response")
            raise AppException(AuthCodes.Validation.INVALID_CREDENTIALS)

        try:
            payload = id_token.verify_oauth2_token(
                id_token_str,
                google_requests.Request(),
                settings.GOOGLE_CLIENT_ID,
            )
        except ValueError:
            logger.warning("google id_token verification failed")
            raise AppException(AuthCodes.Validation.INVALID_CREDENTIALS)

        if not payload.get("email_verified"):
            logger.warning("google email not verified: %s", payload.get("email"))
            raise AppException(AuthCodes.Validation.INVALID_CREDENTIALS)

        email = payload.get("email")
        if not email:
            logger.warning("email missing in google SSO payload")
            raise AppException(AuthCodes.Validation.INVALID_CREDENTIALS)

        user = SSOService._get_user_for_sso(email)
        logger.info("google_login success for email=%s", email)
        return SSOService._build_token_payload(user)
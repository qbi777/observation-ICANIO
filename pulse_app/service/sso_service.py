import logging
import traceback
import requests
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests
from django.conf import settings
from django.contrib.auth import get_user_model

from pulse_app.utils.jwt_utils import JWTTokenUtils
from pulse_app.utils.exception_handler import AppException, success_response
from pulse_app.constants.auth_codes import AuthCodes

logger = logging.getLogger(__name__)
User = get_user_model()


class SSOService:

    @staticmethod
    def _get_user_for_sso(email: str):
        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            raise AppException(AuthCodes.NotFound.USER_NOT_FOUND)

        if not user.is_active:
            raise AppException(AuthCodes.Validation.ACCOUNT_DISABLED)

        return user

    @staticmethod
    def _build_response(user):
        tokens = JWTTokenUtils.generate_tokens_for_user(user)

        return success_response(
            AuthCodes.Success.LOGIN_COMPLETED_SUCCESSFULLY,
            data={
                "user_id": str(user.id),
                "organisation_id": str(user.organization.id) if user.organization else None,
                "is_first_login": user.is_firstlogin,
                "access_token": tokens["access"],
                "refresh_token": tokens["refresh"],
            },
        )

    @staticmethod
    def google_login(request, auth_code: str, redirect_uri: str):
        try:
            logger.info("Google SSO login request received")
            # Validate redirect_uri against allowed list
            allowed_uris = [uri.strip() for uri in settings.GOOGLE_REDIRECT_URIS]
            if redirect_uri not in allowed_uris:
                logger.warning(f"Invalid redirect URI: {redirect_uri}")
                raise AppException(AuthCodes.Validation.INVALID_CREDENTIALS)

            token_response = requests.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": auth_code,
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
                timeout=10,
            )

            if token_response.status_code != 200:
                logger.error(f"Token exchange failed: {token_response.text}")
                raise AppException(AuthCodes.Validation.INVALID_CREDENTIALS)

            logger.info("Token exchange successful")

            token_data = token_response.json()

            id_token_str = token_data.get("id_token")
            if not id_token_str:
                logger.warning("ID token missing in response")
                raise AppException(AuthCodes.Validation.INVALID_CREDENTIALS)

            payload = id_token.verify_oauth2_token(
                id_token_str,
                google_requests.Request(),
                settings.GOOGLE_CLIENT_ID,
            )

            if not payload.get("email_verified"):
                logger.warning(f"Email not verified: {payload.get('email')}")
                raise AppException(AuthCodes.Validation.INVALID_CREDENTIALS)

            email = payload.get("email")
            if not email:
                logger.warning("Email missing in SSO payload")
                raise AppException(AuthCodes.Validation.INVALID_CREDENTIALS)

            user = SSOService._get_user_for_sso(email)
            logger.info(f"SSO login success: {email}")
            return SSOService._build_response(user)

        except AppException:
            raise
        except ValueError:
            logger.warning("Invalid SSO token")
            raise AppException(AuthCodes.Validation.INVALID_CREDENTIALS)
        except Exception:
            logger.error("SSO login failed due to unexpected error")
            logger.error(traceback.format_exc())
            raise AppException(AuthCodes.Validation.LOGIN_FAILED)

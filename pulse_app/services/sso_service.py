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
            raise AppException(AuthCodes.USER_NOT_FOUND)

        if not user.is_active:
            raise AppException(AuthCodes.ACCOUNT_DISABLED)

        return user

    @staticmethod
    def _build_response(user):
        tokens = JWTTokenUtils.generate_tokens_for_user(user)

        return success_response(
            AuthCodes.LOGIN_SUCCESS,
            data={
                "user_id": str(user.id),
                "organisation_id": str(user.organization.id) if user.organization else None,
                "is_first_login": user.is_firstlogin,
                "access_token": tokens["access"],
                "refresh_token": tokens["refresh"],
            },
        )

    @staticmethod
    def google_login(request, auth_code: str):
        try:
            # Step 1 — Exchange auth code for tokens using Client ID + Secret Key
            token_response = requests.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": auth_code,
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "redirect_uri": settings.GOOGLE_REDIRECT_URI,
                    "grant_type": "authorization_code",
                },
                timeout=10,
            )

            if token_response.status_code != 200:
                raise AppException(AuthCodes.INVALID_CREDENTIALS)

            token_data = token_response.json()

            # Step 2 — Extract id_token from response
            id_token_str = token_data.get("id_token")
            if not id_token_str:
                raise AppException(AuthCodes.INVALID_CREDENTIALS)

            # Step 3 — Verify id_token and extract payload
            payload = id_token.verify_oauth2_token(
                id_token_str,
                google_requests.Request(),
                settings.GOOGLE_CLIENT_ID,
            )

            # Step 4 — Check email is verified by Google
            if not payload.get("email_verified"):
                raise AppException(AuthCodes.INVALID_CREDENTIALS)

            # Step 5 — Extract email from payload
            email = payload.get("email")
            if not email:
                raise AppException(AuthCodes.INVALID_CREDENTIALS)

            # Step 6 — Lookup user in DB and return tokens
            user = SSOService._get_user_for_sso(email)
            return SSOService._build_response(user)

        except AppException:
            raise
        except ValueError:
            raise AppException(AuthCodes.INVALID_CREDENTIALS)
        except Exception:
            logger.error(traceback.format_exc())
            raise AppException(AuthCodes.LOGIN_FAILED)
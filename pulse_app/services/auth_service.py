import logging
import traceback
from django.contrib.auth import authenticate, get_user_model
from pulse_app.serializers.auth_serializers import LoginSerializer
from pulse_app.utils.exception_handler import AppException
from pulse_app.utils.jwt_utils import JWTTokenUtils
from pulse_app.constants.auth_codes import AuthCodes
from ..utils.exception_handler import (
    AppException,
    success_response,
    validation_error_response,
)
# from pulse_app.utils.response import success_response, validation_error_response

logger = logging.getLogger(__name__)
User = get_user_model()

class AuthService:
    @staticmethod
    def login(request):
        try:
            serializer = LoginSerializer(data=request.data)
            if not serializer.is_valid():
                return validation_error_response(serializer.errors)

            email = serializer.validated_data["email"]
            password = serializer.validated_data["password"]

            try:
                user = User.objects.get(email=email)
            except User.DoesNotExist:
                raise AppException(AuthCodes.INVALID_CREDENTIALS)

            authenticated_user = authenticate(request, email=email, password=password)
            if not authenticated_user:
                raise AppException(AuthCodes.INVALID_CREDENTIALS)

            if not authenticated_user.is_active:
                raise AppException(AuthCodes.ACCOUNT_DISABLED)

            tokens = JWTTokenUtils.generate_tokens_for_user(authenticated_user)

            return success_response(
                AuthCodes.LOGIN_SUCCESS,
                data={
                    "user_id": str(authenticated_user.id),
                    "organisation_id": str(authenticated_user.organization.id) if authenticated_user.organization else None,
                    "is_first_login": authenticated_user.is_firstlogin,
                    "access_token": tokens["access"],
                    "refresh_token": tokens["refresh"],
                },
            )

        except AppException as e:
            raise
        except Exception as e:
            logger.error(traceback.format_exc())
            raise AppException(AuthCodes.LOGIN_FAILED)
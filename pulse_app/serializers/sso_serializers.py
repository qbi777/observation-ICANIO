from rest_framework import serializers
from django.conf import settings
from ..constants.validation_codes import ValidationCodes
from pulse_app.constants.auth_codes import AuthCodes
from pulse_app.utils.exception_handler import AppException


class GoogleSSOSerializer(serializers.Serializer):
    authCode = serializers.CharField(
        required=True,
        allow_blank=False,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank": ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )

    redirectUri = serializers.CharField(
        required=True,
        allow_blank=False,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank": ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )

    def validate_redirectUri(self, value):
        allowed_uris = [uri.strip() for uri in settings.GOOGLE_REDIRECT_URIS]

        if value not in allowed_uris:
            raise AppException(AuthCodes.Validation.INVALID_CREDENTIALS)

        return value
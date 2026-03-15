
# pulse_app/serializers/auth_serializers.py
from rest_framework import serializers
from ..constants.validation_codes import ValidationCodes
class LoginSerializer(serializers.Serializer):

    """
    Serializer for user login - uses automatic camelCase conversion
    """
    email = serializers.CharField(
        required=True,
        allow_blank=False,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank": ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )
    password = serializers.CharField(
        required=True,
        allow_blank=False,
        write_only=True,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank": ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )

class RefreshTokenSerializer(serializers.Serializer):

    refresh_token = serializers.CharField(
        required=True,
        allow_blank=False,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank": ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )
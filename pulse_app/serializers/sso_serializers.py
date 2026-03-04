from rest_framework import serializers
from ..constants.validation_codes import ValidationCodes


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
# pulse_app/serializers/auth_serializers.py
from rest_framework import serializers
from ..constants.validation_codes import ValidationCodes


class LoginSerializer(serializers.Serializer):
    """Serializer for user login."""
    email = serializers.CharField(
        required=True,
        allow_blank=False,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )
    password = serializers.CharField(
        required=True,
        allow_blank=False,
        write_only=True,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )


class ForgotPasswordSerializer(serializers.Serializer):
    """Step 1 — validate email format and existence."""
    email = serializers.EmailField(
        required=True,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
            "invalid":  ValidationCodes.Input.INVALID_INPUT_DATA,
        },
    )


class VerifyOTPSerializer(serializers.Serializer):
    """Step 2 — validate email + OTP."""
    email = serializers.EmailField(
        required=True,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "invalid":  ValidationCodes.Input.INVALID_INPUT_DATA,
        },
    )
    otp = serializers.CharField(
        required=True,
        min_length=6,
        max_length=6,
        error_messages={
            "required":   ValidationCodes.Input.FIELD_REQUIRED,
            "blank":      ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
            "min_length": ValidationCodes.Input.INVALID_INPUT_DATA,
            "max_length": ValidationCodes.Input.INVALID_INPUT_DATA,
        },
    )


class ResetPasswordSerializer(serializers.Serializer):
    """Step 3 — email + new password + confirm password."""
    email = serializers.EmailField(
        required=True,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "invalid":  ValidationCodes.Input.INVALID_INPUT_DATA,
        },
    )
    password = serializers.CharField(
        required=True,
        min_length=6,
        write_only=True,
        error_messages={
            "required":   ValidationCodes.Input.FIELD_REQUIRED,
            "blank":      ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
            "min_length": ValidationCodes.Input.INVALID_INPUT_DATA,
        },
    )
    confirm_password = serializers.CharField(
        required=True,
        write_only=True,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )

    def validate(self, data):
        # Check passwords match
        if data["password"] != data["confirm_password"]:
            raise serializers.ValidationError({
                "confirm_password": "Passwords do not match."
            })
        # Check minimum length
        if len(data["password"]) < 6:
            raise serializers.ValidationError({
                "password": ValidationCodes.Input.INVALID_INPUT_DATA
            })
        return data
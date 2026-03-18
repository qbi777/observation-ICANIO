# pulse_app/serializers/auth_serializers.py
import re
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


class ResendOTPSerializer(serializers.Serializer):
    """Resend OTP — only needs email."""
    email = serializers.EmailField(
        required=True,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "invalid":  ValidationCodes.Input.INVALID_INPUT_DATA,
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
        min_length=8,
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

    def validate_password(self, value):
        errors = []

        # Minimum length
        if len(value) < 8:
            errors.append("Password must be at least 8 characters.")

        # Uppercase letter
        if not re.search(r'[A-Z]', value):
            errors.append("Password must contain at least one uppercase letter.")

        # Lowercase letter
        if not re.search(r'[a-z]', value):
            errors.append("Password must contain at least one lowercase letter.")

        # Number
        if not re.search(r'[0-9]', value):
            errors.append("Password must contain at least one number.")

        # Special character
        if not re.search(r'[!@#$%^&*(),.?\":{}|<>]', value):
            errors.append("Password must contain at least one special character.")

        if errors:
            raise serializers.ValidationError(errors)

        return value

    def validate(self, data):
        if data["password"] != data["confirm_password"]:
            raise serializers.ValidationError({
                "confirm_password": "Passwords do not match."
            })
        return data
class RefreshTokenSerializer(serializers.Serializer):

    refresh_token = serializers.CharField(
        required=True,
        allow_blank=False,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank": ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )

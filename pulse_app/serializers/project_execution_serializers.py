# pulse_app/serializers/project_execution_serializers.py
"""
Input-only serializers for Project Execution endpoints.
Responsibility: validate incoming request data.
No DB calls. No business logic. No response building.
"""
from rest_framework import serializers

from pulse_app.constants.validation_codes import ValidationCodes

STATUS_CHOICES = ["yes", "no"]


class PECategoryCreateSerializer(serializers.Serializer):
    name              = serializers.CharField(
        max_length=255,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )
    weight_percentage = serializers.DecimalField(
        max_digits=5, decimal_places=2, required=False, allow_null=True,
    )


class PECategoryUpdateSerializer(serializers.Serializer):
    name              = serializers.CharField(
        max_length=255,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )
    weight_percentage = serializers.DecimalField(
        max_digits=5, decimal_places=2, required=False, allow_null=True,
    )


class PEOutcomeCreateSerializer(serializers.Serializer):
    category          = serializers.UUIDField(
        error_messages={"required": ValidationCodes.Input.FIELD_REQUIRED},
    )
    name              = serializers.CharField(
        max_length=255,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )
    weight_percentage = serializers.DecimalField(
        max_digits=5, decimal_places=2, required=False, allow_null=True,
    )


class PEOutcomeUpdateSerializer(serializers.Serializer):
    name              = serializers.CharField(
        max_length=255,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )
    weight_percentage = serializers.DecimalField(
        max_digits=5, decimal_places=2, required=False, allow_null=True,
    )


class PESubOutcomeCreateSerializer(serializers.Serializer):
    outcome           = serializers.UUIDField(
        error_messages={"required": ValidationCodes.Input.FIELD_REQUIRED},
    )
    name              = serializers.CharField(
        max_length=255,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )
    weight_percentage = serializers.DecimalField(
        max_digits=5, decimal_places=2, required=False, allow_null=True,
    )


class PESubOutcomeUpdateSerializer(serializers.Serializer):
    name              = serializers.CharField(
        max_length=255,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )
    weight_percentage = serializers.DecimalField(
        max_digits=5, decimal_places=2, required=False, allow_null=True,
    )


class PEReviewCreateSerializer(serializers.Serializer):
    outcome     = serializers.UUIDField(
        error_messages={"required": ValidationCodes.Input.FIELD_REQUIRED},
    )
    sub_outcome = serializers.UUIDField(required=False, allow_null=True)
    status      = serializers.ChoiceField(
        choices=STATUS_CHOICES,
        error_messages={
            "required":       ValidationCodes.Input.FIELD_REQUIRED,
            "invalid_choice": ValidationCodes.Input.INVALID_INPUT_DATA,
        },
    )
    month       = serializers.CharField(
        max_length=20,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )
    year        = serializers.IntegerField(
        error_messages={"required": ValidationCodes.Input.FIELD_REQUIRED},
    )
    comments    = serializers.CharField(required=False, allow_blank=True, default="")


class PEReviewUpdateSerializer(serializers.Serializer):
    status   = serializers.ChoiceField(
        choices=STATUS_CHOICES,
        error_messages={
            "required":       ValidationCodes.Input.FIELD_REQUIRED,
            "invalid_choice": ValidationCodes.Input.INVALID_INPUT_DATA,
        },
    )
    comments = serializers.CharField(required=False, allow_blank=True, default="")
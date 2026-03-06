# pulse_app/serializers/tech_execution_serializers.py
"""
Input-only serializers for Tech Execution endpoints.
Responsibility: validate incoming request data.
No DB calls. No business logic. No response building.
"""
from rest_framework import serializers

from pulse_app.constants.validation_codes import ValidationCodes


class TechCategoryCreateSerializer(serializers.Serializer):
    name = serializers.CharField(
        max_length=255,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )


class TechCategoryUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(
        max_length=255,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )


class TechMetricCreateSerializer(serializers.Serializer):
    category           = serializers.UUIDField(
        error_messages={"required": ValidationCodes.Input.FIELD_REQUIRED},
    )
    sub_category       = serializers.CharField(
        max_length=255,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )
    metric_percentage  = serializers.DecimalField(
        max_digits=5, decimal_places=2,
        error_messages={"required": ValidationCodes.Input.FIELD_REQUIRED},
    )
    scoring_criteria   = serializers.IntegerField(default=5)
    weight_percentage  = serializers.DecimalField(
        max_digits=5, decimal_places=2, required=False, allow_null=True,
    )


class TechMetricUpdateSerializer(serializers.Serializer):
    sub_category       = serializers.CharField(
        max_length=255,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )
    metric_percentage  = serializers.DecimalField(
        max_digits=5, decimal_places=2,
        error_messages={"required": ValidationCodes.Input.FIELD_REQUIRED},
    )
    scoring_criteria   = serializers.IntegerField(required=False)
    weight_percentage  = serializers.DecimalField(
        max_digits=5, decimal_places=2, required=False, allow_null=True,
    )


class TechReviewCreateSerializer(serializers.Serializer):
    master_metric = serializers.UUIDField(
        error_messages={"required": ValidationCodes.Input.FIELD_REQUIRED},
    )
    weightage     = serializers.UUIDField(
        error_messages={"required": ValidationCodes.Input.FIELD_REQUIRED},
    )
    month         = serializers.CharField(
        max_length=20,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )
    year          = serializers.IntegerField(
        error_messages={"required": ValidationCodes.Input.FIELD_REQUIRED},
    )
    comments      = serializers.CharField(required=False, allow_blank=True, default="")


class TechReviewUpdateSerializer(serializers.Serializer):
    weightage = serializers.UUIDField(required=False, allow_null=True)
    comments  = serializers.CharField(required=False, allow_blank=True, default="")
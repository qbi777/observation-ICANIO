# pulse_app/serializers/tech_weightage_serializers.py
"""
Input-only serializers for Tech Weightage endpoints.
Responsibility: validate incoming request data.
No DB calls. No business logic. No response building.
"""
from rest_framework import serializers
from pulse_app.constants.validation_codes import ValidationCodes


class TechWeightageCreateSerializer(serializers.Serializer):
    value = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        error_messages={"required": ValidationCodes.Input.FIELD_REQUIRED},
    )
    label = serializers.CharField(
        max_length=255,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )


class TechWeightageUpdateSerializer(serializers.Serializer):
    label = serializers.CharField(
        max_length=255,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )
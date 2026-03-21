"""
pulse_app/serializers/industry_serializer.py

Request validation serializer for Industry CRUD endpoints.
"""
from rest_framework import serializers


class IndustryRequestSerializer(serializers.Serializer):
    """Validates POST (create) and PUT (update) request bodies."""
    name = serializers.CharField(
        max_length=255,
        required=True,
        allow_blank=False,
        error_messages={
            "required":   "Industry name is required.",
            "blank":      "Industry name cannot be blank.",
            "max_length": "Industry name cannot exceed 255 characters.",
        },
    )

    def validate_name(self, value):
        return value.strip()
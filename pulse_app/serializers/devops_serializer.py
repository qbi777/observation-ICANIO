"""
pulse_app/serializers/devops_serializers.py

Input-only serializers for DevOps Execution endpoints.
Responsibility: validate incoming request data.
No DB calls. No business logic. No response building.
"""
from rest_framework import serializers

from pulse_app.constants.validation_codes import ValidationCodes
from pulse_app.constants.project.devops_codes import DevOpsCodes

STATUS_CHOICES = ["Yes", "No"]

class DevOpsChecklistCreateSerializer(serializers.Serializer):
    checklist = serializers.CharField(
        max_length=500,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )
    scores = serializers.IntegerField(default=10)


class DevOpsChecklistUpdateSerializer(serializers.Serializer):
    checklist = serializers.CharField(
        max_length=500,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )
    scores = serializers.IntegerField(
        error_messages={"required": ValidationCodes.Input.FIELD_REQUIRED},
    )


class DevOpsReviewCreateSerializer(serializers.Serializer):
    checklist = serializers.UUIDField(
        error_messages={"required": ValidationCodes.Input.FIELD_REQUIRED},
    )
    audit_item = serializers.CharField(
        max_length=500,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )
    status = serializers.ChoiceField(
        choices=STATUS_CHOICES,
        error_messages={
            "required":       ValidationCodes.Input.FIELD_REQUIRED,
            "invalid_choice": ValidationCodes.Input.INVALID_INPUT_DATA,
        },
    )
    month = serializers.CharField(
        max_length=20,
        error_messages={
            "required": ValidationCodes.Input.FIELD_REQUIRED,
            "blank":    ValidationCodes.Input.FIELD_CANNOT_BE_BLANK,
        },
    )
    year = serializers.IntegerField(
        error_messages={"required": ValidationCodes.Input.FIELD_REQUIRED},
    )
    actual_score = serializers.FloatField(
        required=False,
        default=0.0,
        min_value=0.0,
        error_messages={"invalid": ValidationCodes.Input.INVALID_INPUT_DATA},
    )
    comment = serializers.CharField(required=False, allow_blank=True, default="")


class DevOpsReviewUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=STATUS_CHOICES,
        error_messages={
            "required":       ValidationCodes.Input.FIELD_REQUIRED,
            "invalid_choice": ValidationCodes.Input.INVALID_INPUT_DATA,
        },
    )
    comment = serializers.CharField(required=False, allow_blank=True, default="")

class DevOpsReviewResponseSerializer:
    """
    Response builder for DevOpsReview model instances.
    Called by the service to build the return dict.
    No DRF fields — just a static method that converts a model to a dict.
    """

    @staticmethod
    def serialize(review) -> dict:
        return {
            "id":           str(review.id),
            "checklist_id": str(review.checklist_id),
            "checklist":    review.snapshot_checklist_name,
            "max_score":    review.snapshot_max_score,
            "audit_item":   review.audit_item,
            "status":       review.status,
            "actual_score": float(review.actual_score or 0),
            "comment":      review.comment,
            "month":        review.month,
            "year":         review.year,
        }
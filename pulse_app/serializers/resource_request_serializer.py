"""
pulse_app/serializers/resource_request_serializer.py

Input serializers — validation only, no DB writes, no business logic.
Output shapes are built as plain dicts in the service layer.

Serializers:
  ResourceRequestCreateSerializer  — POST  /resource-requests
  ResourceRequestUpdateSerializer  — PATCH /resource-requests/:id
  ResourceRequestCancelSerializer  — DELETE /resource-requests/:id  (body)
"""
from rest_framework import serializers


# ── Create ─────────────────────────────────────────────────────────────────────

class ResourceRequestCreateSerializer(serializers.Serializer):
    """
    Validates the body for raising a new resource request.
    requested_by_id is resolved from request.user in the controller
    and is NOT part of the request body.
    """
    project_id       = serializers.UUIDField()
    requested_to_id  = serializers.UUIDField()
    employee_id      = serializers.UUIDField()
    designation_id   = serializers.UUIDField(required=False, allow_null=True)
    message          = serializers.CharField(
        max_length=1000, required=False, allow_blank=True, allow_null=True
    )


# ── Update (approve / reject) ──────────────────────────────────────────────────

class ResourceRequestUpdateSerializer(serializers.Serializer):
    """
    Validates the PATCH body for approve or reject actions.
    rejection_reason is required when status = rejected.
    """
    VALID_STATUSES = ["approved", "rejected"]

    status           = serializers.ChoiceField(choices=VALID_STATUSES)
    rejection_reason = serializers.CharField(
        max_length=1000, required=False, allow_blank=True, allow_null=True
    )

    def validate(self, data):
        if data["status"] == "rejected":
            reason = data.get("rejection_reason", "")
            if not reason or not reason.strip():
                raise serializers.ValidationError(
                    {"rejection_reason": "This field is required when rejecting a request."}
                )
        return data
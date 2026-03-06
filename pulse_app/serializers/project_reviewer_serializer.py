# pulse_app/serializers/project_reviewer_serializer.py
"""
Serializers for reviewer assignment.
Input classes: validate UUIDs only — no DB calls, no business logic.
Output class:  ProjectReviewerSerializer — read-only, used to shape service data for response.
"""
from rest_framework import serializers

from pulse_app.constants.validation_codes import ValidationCodes


# ── Input serializers (used in controller for validation) ─────────────────────

class ProjectReviewerCreateSerializer(serializers.Serializer):
    """POST — assign all three reviewers to a project."""
    tech_execution_reviewer    = serializers.UUIDField(
        error_messages={"required": ValidationCodes.Input.FIELD_REQUIRED},
    )
    project_execution_reviewer = serializers.UUIDField(
        error_messages={"required": ValidationCodes.Input.FIELD_REQUIRED},
    )
    devops_reviewer            = serializers.UUIDField(
        error_messages={"required": ValidationCodes.Input.FIELD_REQUIRED},
    )


class ProjectReviewerUpdateSerializer(serializers.Serializer):
    """PUT — all fields optional, update only what is provided."""
    tech_execution_reviewer    = serializers.UUIDField(required=False)
    project_execution_reviewer = serializers.UUIDField(required=False)
    devops_reviewer            = serializers.UUIDField(required=False)


# ── Output serializer (used after service returns data, to shape response) ─────

class ProjectReviewerSerializer(serializers.Serializer):
    """
    Read-only. Used by project_controller to serialize the reviewer object
    returned from ReviewerService. Not used for input validation.
    """
    id                         = serializers.UUIDField(read_only=True)
    project                    = serializers.UUIDField(
        source="project_id", read_only=True
    )
    tech_execution_reviewer    = serializers.SerializerMethodField()
    project_execution_reviewer = serializers.SerializerMethodField()
    devops_reviewer            = serializers.SerializerMethodField()
    updated_at                 = serializers.DateTimeField(read_only=True)

    def get_tech_execution_reviewer(self, obj):
        return str(obj.tech_execution_id) if obj.tech_execution_id else None

    def get_project_execution_reviewer(self, obj):
        return str(obj.project_execution_id) if obj.project_execution_id else None

    def get_devops_reviewer(self, obj):
        return str(obj.devops_id) if obj.devops_id else None
from jsonschema import validate
from rest_framework import serializers
from pulse_app.model import Project, ProjectResourceRequirement
from pulse_app.model import Designation
from pulse_app.constants.validation_codes import ValidationCodes
from pulse_app.utils.exception_handler import AppException
class ProjectCreateSerializer(serializers.Serializer):

    project_name = serializers.CharField(max_length=200)
    project_scope = serializers.CharField(required=False, allow_blank=True)
    description = serializers.CharField(required=False, allow_blank=True)

    project_type_id = serializers.UUIDField()
    delivery_manager_id = serializers.UUIDField()
    status_id = serializers.UUIDField()

    start_date = serializers.DateField()
    end_date = serializers.DateField(required=False, allow_null=True)

    resources = serializers.ListField(child=serializers.DictField(), required=False)
    # ------------------------------
    # Validate unique project name per org + client
    # ------------------------------
    def validate_project_name(self, value):
        org_id = self.context.get("org_id")
        project = self.instance  # current project (for update)

        qs = Project.objects.filter(
            name__iexact=value.strip(),
            organization_id=org_id,
            is_deleted=False
        )

        if project:
            qs = qs.exclude(id=project.id)

        if qs.exists():
            raise AppException(ValidationCodes.Input.NAME_ALREADY_EXISTS)

        return value.strip()

    # ------------------------------
    # Validate resources payload
    # ------------------------------
    def validate_resources(self, value):
        for idx, res in enumerate(value):

            required_fields = [
                "role_id", "count", "amount",
                "currency_id", "is_billable", "billing_type_id"
            ]

            for field in required_fields:
                if field not in res:
                    raise serializers.ValidationError(f"{field} missing at index {idx}")

            # boolean check
            if not isinstance(res["is_billable"], bool):
                raise serializers.ValidationError(f"is_billable must be true/false at index {idx}")

        return value
    
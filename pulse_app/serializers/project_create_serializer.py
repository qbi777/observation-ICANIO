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
            if "role_id" not in res:
                raise serializers.ValidationError(f"Resource at index {idx} missing 'role_id'")
            if "count" not in res:
                raise serializers.ValidationError(f"Resource at index {idx} missing 'count'")
            if "amount" not in res:
                raise serializers.ValidationError(f"Resource at index {idx} missing 'amount'")
            if "currency_id" not in res:
                raise serializers.ValidationError(f"Resource at index {idx} missing 'currency_id'")
        return value
    def create(self, validated_data):

        org_id = self.context["org_id"]
        client_id = self.context["client_id"]
        user_id = self.context["user_id"]

        resources = validated_data.pop("resources", [])

        project = Project.objects.create(
            name=validated_data.pop("project_name"),
            project_scope=validated_data.pop("project_scope", None),
            project_description=validated_data.pop("description", None),

            project_type_id=validated_data.pop("project_type_id"),
            project_status_id=validated_data.pop("status_id"),
            delivery_manager_id=validated_data.pop("delivery_manager_id"),

            start_date=validated_data["start_date"],
            end_date=validated_data.get("end_date"),

            organization_id=org_id,
            client_id=client_id,
            created_by_id=user_id,
        )

        # Save resource requirements
        for res in resources:
            print("RESOURCE PAYLOAD:", res)

            ProjectResourceRequirement.objects.create(
                project=project,
                designation_id=res["role_id"],
                organisation_id=org_id,
                count=res["count"],
                amount=res["amount"],
                currency_id=res["currency_id"],
                created_by_id=user_id
            )

        print("CREATED PROJECT:", project.id, project.name) 
        return project

from rest_framework import serializers
from django.db import transaction

from pulse_app.models import (
    Project,
    ProjectResourceRequirement,

)
from pulse_app.model.billing_type_master import BillingType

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
    # Validate unique project name
    # ------------------------------
    def validate_project_name(self, value):
        org_id = self.context.get("org_id")

        if Project.objects.filter(
            name=value.strip(),
            organization_id=org_id,
            is_deleted=False
        ).exists():
            raise AppException(ValidationCodes.Input.NAME_ALREADY_EXISTS)

        return value.strip()

    # ------------------------------
    # Validate resources payload
    # ------------------------------
    def validate_resources(self, value):
        for idx, res in enumerate(value):

            required_fields = ["role_id", "count", "amount", "currency_id", "billing_type_id"]

            for field in required_fields:
                if field not in res:
                    raise serializers.ValidationError(
                        f"Resource at index {idx} missing '{field}'"
                    )

            # Validate billing_type_id exists
            if not BillingType.objects.filter(id=res["billing_type_id"]).exists():
                raise serializers.ValidationError(
                    f"Invalid billing_type_id at index {idx}"
                )

            if "experience" in res and res["experience"] is not None:
                try:
                    float(res["experience"])
                except (TypeError, ValueError):
                    raise serializers.ValidationError(
                        f"experience at index {idx} must be a number"
                    )

            if "percentage" in res and res["percentage"] is not None:
                try:
                    val = float(res["percentage"])
                    if val < 0 or val > 100:
                        raise serializers.ValidationError(
                            f"percentage at index {idx} must be between 0 and 100"
                        )
                except (TypeError, ValueError):
                    raise serializers.ValidationError(
                        f"percentage at index {idx} must be a number"
                    )

        return value

    # ------------------------------
    # Create project + resources
    # ------------------------------
    @transaction.atomic
    def create(self, validated_data):

        org_id = self.context.get("org_id")
        client_id = self.context.get("client_id")
        user_id = self.context.get("user_id")

        if not all([org_id, client_id, user_id]):
            raise AppException("Missing required context data")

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

        # ------------------------------
        # Save resource requirements
        # ------------------------------
        for res in resources:

            amount = float(res["amount"])
            count = int(res["count"])

            billing_type = BillingType.objects.get(id=res["billing_type_id"])
            billing_name = billing_type.billing_type.strip().lower()

            # Calculate cost_per_hour
            if billing_name == "hourly":
                per_hour = amount
            elif billing_name == "daily":
                per_hour = amount / 8
            elif billing_name == "weekly":
                per_hour = amount / 48
            elif billing_name == "monthly":
                per_hour = amount / 160
            else:
                per_hour = 0

            ProjectResourceRequirement.objects.create(
                project=project,
                designation_id=res["role_id"],
                organization_id=org_id,
                count=count,
                amount=amount,
                billing_type=billing_type,   # Store the billing type reference
                cost_per_hour=round(per_hour, 2),
                currency_id=res["currency_id"],
                created_by_id=user_id
            )

        return project
from rest_framework import serializers
from pulse_app.model import Project, ProjectResourceRequirement, BillingType
from pulse_app.utils.exception_handler import AppException
from pulse_app.constants.validation_codes import ValidationCodes


class ProjectUpdateSerializer(serializers.Serializer):

    project_name = serializers.CharField(max_length=200)
    project_scope = serializers.CharField(required=False, allow_blank=True)
    description = serializers.CharField(required=False, allow_blank=True)

    project_type_id = serializers.UUIDField()
    delivery_manager_id = serializers.UUIDField()
    status_id = serializers.UUIDField()

    start_date = serializers.DateField()
    end_date = serializers.DateField(required=False, allow_null=True)

    resources = serializers.ListField(child=serializers.DictField(), required=False)

    # -------------------------------
    # VALIDATION
    # -------------------------------
    def validate_project_name(self, value):
        org_id = self.context.get("org_id")
        client_id = self.context.get("client_id")
        project = self.instance

        queryset = Project.objects.filter(
            name=value.strip(),
            organization_id=org_id,
            client_id=client_id,
            is_deleted=False
        )

        if project:
            queryset = queryset.exclude(id=project.id)

        if queryset.exists():
            raise AppException(ValidationCodes.Input.NAME_ALREADY_EXISTS)

        return value.strip()

    # -------------------------------
    # UPDATE METHOD
    # -------------------------------
    def update(self, instance, validated_data):
        org_id = self.context["org_id"]
        client_id = self.context["client_id"]
        user_id = self.context["user_id"]

        # -------------------------------
        # Update Project Fields
        # -------------------------------
        instance.name = validated_data.get("project_name", instance.name)
        instance.project_scope = validated_data.get("project_scope", instance.project_scope)
        instance.project_description = validated_data.get("description", instance.project_description)
        instance.project_type_id = validated_data.get("project_type_id", instance.project_type_id)
        instance.project_status_id = validated_data.get("status_id", instance.project_status_id)
        instance.delivery_manager_id = validated_data.get("delivery_manager_id", instance.delivery_manager_id)
        instance.start_date = validated_data.get("start_date", instance.start_date)
        instance.end_date = validated_data.get("end_date", instance.end_date)
        instance.updated_by_id = user_id
        instance.client_id = client_id

        instance.save()

        # -------------------------------
        # Handle Resources
        # -------------------------------
        resources = validated_data.get("resources", [])

        if resources:
            # You can change to soft delete if needed
            ProjectResourceRequirement.objects.filter(project=instance).delete()

            # Standard hours
            HOURS_DAY = 8
            HOURS_WEEK = 48
            HOURS_MONTH = 160

            for res in resources:
                amount = res.get("amount", 0)
                billing_type_id = res.get("billing_type_id")
                count = res.get("count", 0)

                per_hour = 0

                # -------------------------------
                # PER HOUR CALCULATION
                # -------------------------------
                if billing_type_id:
                    billing = BillingType.objects.filter(id=billing_type_id).first()

                    if billing:
                        billing_name = billing.billing_type.lower()

                        if billing_name == "hourly":
                            per_hour = amount
                        elif billing_name == "daily":
                            per_hour = amount / HOURS_DAY
                        elif billing_name == "weekly":
                            per_hour = amount / HOURS_WEEK
                        elif billing_name == "monthly":
                            per_hour = amount / HOURS_MONTH

                # -------------------------------
                # CREATE RESOURCE
                # -------------------------------
                ProjectResourceRequirement.objects.create(
                    project=instance,
                    organisation_id=org_id,
                    designation_id=res.get("designation_id"),   #  FIXED
                    count=count,
                    amount=amount,
                    currency_id=res.get("currency_id"),
                    billing_type_id=billing_type_id,
                    cost_per_hour=round(per_hour, 2),  #  CALCULATED
                    created_by_id=user_id
                )

        return instance
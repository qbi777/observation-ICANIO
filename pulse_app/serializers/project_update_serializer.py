from rest_framework import serializers
from pulse_app.model import Project, ProjectResourceRequirement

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

    def update(self, instance, validated_data):
        org_id = self.context["org_id"]
        client_id = self.context["client_id"]
        user_id = self.context["user_id"]

        # Update main fields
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

        # Handle resources
        resources = validated_data.get("resources", [])
        if resources:
            # Optional: Clear old resources
            ProjectResourceRequirement.objects.filter(project=instance).delete()
            for res in resources:
                ProjectResourceRequirement.objects.create(
                    project=instance,
                    designation_id=res["role_id"],
                    organisation_id=org_id,
                    count=res["count"],
                    amount=res["amount"],
                    currency_id=res["currency_id"],
                    created_by_id=user_id
                )

        return instance

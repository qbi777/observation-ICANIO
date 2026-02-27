# pulse_app/serializers/tech_execution_master_category_serializer.py

from rest_framework import serializers
from pulse_app.model.tech_execution_master_category import TechExecutionMasterCategory
from pulse_app.model.organisation import Organisation


def get_org_id_from_db():
    org = Organisation.objects.filter(is_deleted=False).first()
    if not org:
        raise ValueError("No active organisation found in the database.")
    return org.id


class TechExecutionMasterCategorySerializer(serializers.ModelSerializer):

    class Meta:
        model  = TechExecutionMasterCategory
        fields = ["id", "name"]

    def validate_name(self, value):
        # On create — check for duplicate name
        if not self.instance:
            duplicate = TechExecutionMasterCategory.objects.filter(
                name=value,
                is_deleted=False
            ).first()
            if duplicate:
                raise serializers.ValidationError(
                    f"A category named '{value}' already exists."
                )
        return value

    def create(self, validated_data):
        request = self.context.get("request")
        org_id  = self.context.get("org_id") or get_org_id_from_db()

        return TechExecutionMasterCategory.objects.create(
            name=validated_data["name"],
            org_id=org_id,
            created_by=request.user,
            updated_by=request.user,
        )

    def update(self, instance, validated_data):
        request = self.context.get("request")
        instance.name       = validated_data.get("name", instance.name)
        instance.updated_by = request.user
        instance.save(update_fields=["name", "updated_by", "updated_at"])
        return instance
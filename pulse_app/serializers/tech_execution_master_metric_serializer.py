# pulse_app/serializers/tech_execution_master_metric_serializer.py

from rest_framework import serializers
from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric
from pulse_app.model.organisation import Organisation


def get_org_id_from_db():
    org = Organisation.objects.filter(is_deleted=False).first()
    if not org:
        raise ValueError("No active organisation found in the database.")
    return org.id


class TechExecutionMasterMetricSerializer(serializers.ModelSerializer):

    class Meta:
        model  = TechExecutionMasterMetric
        fields = [
            "id",
            "category",
            "sub_category",
            "metric_percentage",
            "weight_percentage",
            "scoring_criteria",
        ]

    def validate_category(self, value):
        if value.is_deleted:
            raise serializers.ValidationError("Category is deleted.")
        return value

    def create(self, validated_data):
        request  = self.context.get("request")
        category = validated_data.get("category")

        org_id = (
            self.context.get("org_id")
            or getattr(category, "org_id", None)
            or get_org_id_from_db()
        )

        return TechExecutionMasterMetric.objects.create(
            **validated_data,
            org_id=org_id,        # ← plain UUID field, not a FK
            created_by=request.user,
            updated_by=request.user,
        )

    def update(self, instance, validated_data):
        request = self.context.get("request")
        for field in ["sub_category", "metric_percentage", "weight_percentage", "scoring_criteria"]:
            if field in validated_data:
                setattr(instance, field, validated_data[field])
        instance.updated_by = request.user
        instance.save(update_fields=[
            "sub_category", "metric_percentage", "weight_percentage",
            "scoring_criteria", "updated_by", "updated_at"
        ])
        return instance
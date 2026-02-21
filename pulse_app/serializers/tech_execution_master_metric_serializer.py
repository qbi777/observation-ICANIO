from rest_framework import serializers
from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric
from pulse_app.model.tech_execution_master_category import TechExecutionMasterCategory


class TechExecutionMasterMetricSerializer(serializers.ModelSerializer):

    class Meta:
        model = TechExecutionMasterMetric
        fields = [
            "id",
            "category",
            "sub_category",
            "metric_percentage",
            "weight_percentage",
            "scoring_criteria"
        ]

    def validate_category(self, value):
        if value.is_deleted:
            raise serializers.ValidationError("Category is deleted.")
        return value

    def create(self, validated_data):
        request = self.context.get("request")

        return TechExecutionMasterMetric.objects.create(
            **validated_data,
            created_by=request.user,
            updated_by=request.user
        )
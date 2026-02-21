from rest_framework import serializers
from pulse_app.model.tech_execution_master_category import TechExecutionMasterCategory


class TechExecutionMasterCategorySerializer(serializers.ModelSerializer):

    class Meta:
        model = TechExecutionMasterCategory
        fields = ["id", "name"]

    def create(self, validated_data):
        request = self.context.get("request")

        return TechExecutionMasterCategory.objects.create(
            name=validated_data["name"],
            created_by=request.user,
            updated_by=request.user
        )
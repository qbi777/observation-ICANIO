from rest_framework import serializers
from pulse_app.model import ProjectReviewer, User

class ProjectReviewerSerializer(serializers.ModelSerializer):
    tech_execution_reviewer = serializers.CharField(source="tech_execution.id")
    project_execution_reviewer = serializers.CharField(source="project_execution.id")
    devops_reviewer = serializers.CharField(source="devops.id")
    class Meta:
        model = ProjectReviewer
        fields = [
            "id",
            "project",
            "tech_execution_reviewer",
            "project_execution_reviewer",
            "devops_reviewer",
            "created_by",
            'updated_at'
        ]
        read_only_fields = ["id", "created_by", "updated_by", "created_at", "updated_at"]

    def create(self, validated_data):
        user = self.context['request'].user
        validated_data['created_by'] = user
        validated_data['updated_by'] = user
        return super().create(validated_data)

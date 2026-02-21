# pulse_app/serializers/project_consolidation_serializer.py

from rest_framework import serializers
from pulse_app.model.project_consolidation import ProjectConsolidation


class ProjectConsolidationSerializer(serializers.ModelSerializer):

    # Colour coding based on score vs target
    technical_status = serializers.SerializerMethodField()
    execution_status = serializers.SerializerMethodField()
    devops_status    = serializers.SerializerMethodField()

    class Meta:
        model  = ProjectConsolidation
        fields = [
            "id",
            "project",
            "month",
            "summary",
            # Technical
            "technical_score",
            "technical_target",
            "technical_status",
            # Execution
            "execution_score",
            "execution_target",
            "execution_status",
            # DevOps
            "devops_score",
            "devops_target",
            "devops_status",
            # Audit
            "created_at",
            "updated_at",
        ]

    def _get_status(self, score, target):
        """
        Returns colour status based on score vs target:
          green  → score >= target
          red    → score < target
          grey   → target not set (0)
        """
        if not target or float(target) == 0:
            return "grey"
        return "green" if float(score) >= float(target) else "red"

    def get_technical_status(self, obj):
        return self._get_status(obj.technical_score, obj.technical_target)

    def get_execution_status(self, obj):
        return self._get_status(obj.execution_score, obj.execution_target)

    def get_devops_status(self, obj):
        return self._get_status(obj.devops_score, obj.devops_target)
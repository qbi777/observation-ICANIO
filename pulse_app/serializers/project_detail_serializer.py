from rest_framework import serializers
from pulse_app.model import Project, ProjectType, ProjectStatus, User

class ProjectDetailSerializer(serializers.ModelSerializer):
    project_type = serializers.SerializerMethodField()
    project_status = serializers.SerializerMethodField()
    delivery_manager = serializers.SerializerMethodField()
    resources = serializers.SerializerMethodField()
    
    class Meta:
        model = Project
        fields = [
            "id",
            "name",
            "start_date",
            "end_date",
            "project_description",
            "project_scope",
            "project_type",
            "project_status",
            "delivery_manager",
            "resources"
        ]

    def get_project_type(self, obj):
        return obj.project_type.name if obj.project_type else None

    def get_project_status(self, obj):
        return obj.project_status.name if obj.project_status else None

    def get_delivery_manager(self, obj):
        if obj.delivery_manager:
            return f"{obj.delivery_manager.first_name} {obj.delivery_manager.last_name}"
        return None
    
    def get_resources(self, obj):
        resources = obj.resource_requirements.filter(is_deleted=False)

        return [
            {
                "designation": r.designation.name if r.designation else None,
                "count": r.count,
                "amount": r.amount,
                "currency": r.currency.code if r.currency else None
            }
            for r in resources
        ]

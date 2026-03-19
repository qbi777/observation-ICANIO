from rest_framework import serializers
from pulse_app.model import Project, ProjectType, ProjectStatus, User,Currency
from django.db.models import Sum


class ProjectDetailSerializer(serializers.ModelSerializer):
    project_type = serializers.SerializerMethodField()
    project_status = serializers.SerializerMethodField()
    delivery_manager = serializers.SerializerMethodField()
    resources = serializers.SerializerMethodField()

    project_type = serializers.SerializerMethodField()
    project_status = serializers.SerializerMethodField()

    client_id = serializers.UUIDField(source="client.id", read_only=True)
    client_name = serializers.CharField(source="client.name", read_only=True)
    
    delivery_manager = serializers.SerializerMethodField()
    
    total_amount = serializers.SerializerMethodField()
    currency = serializers.UUIDField(source="resource_requirements__currency.id", read_only=True)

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
            "client_id",
            "client_name",
            "delivery_manager",
            "resources",
            "total_amount",
            "currency",
        ]

    def get_project_type(self, obj):
        # return obj.project_type.name if obj.project_type else None
        return {"id": obj.project_type.id, "name": obj.project_type.name} if obj.project_type else None

    def get_project_status(self, obj):
        # return obj.project_status.name if obj.project_status else None
        return {"id": obj.project_status.id, "name": obj.project_status.name} if obj.project_status else None

    def get_delivery_manager(self, obj):
        if obj.delivery_manager:
            return {
                "id": obj.delivery_manager.id,
                "name": f"{obj.delivery_manager.first_name} {obj.delivery_manager.last_name}"
            }
        return None
    
    def get_resources(self, obj):
        resources = obj.resource_requirements.filter(is_deleted=False)

        return [
            {
                "designation": {
                    "id": r.designation.id,
                    "name": r.designation.name
                } if r.designation else {"id": "", "name": ""},

                "count": r.count,
                "amount": r.amount,

                "currency": {
                    "id": r.currency.id,
                    "symbol": r.currency.symbol
                } if r.currency else None,
                "is_billable": r.is_billable,
                "billing_type": {
                    "id": r.billing_type.id,
                    "name": r.billing_type.billing_type
                } if r.billing_type else None
            }
            for r in resources
        ]
    
    def get_total_amount(self, obj):
        return obj.resource_requirements.filter(
            is_deleted=False
        ).aggregate(total=Sum("amount"))["total"] or 0

    


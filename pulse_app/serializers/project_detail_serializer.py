from rest_framework import serializers
from pulse_app.model import Project
from django.db.models import Sum


class ProjectDetailSerializer(serializers.ModelSerializer):
    project_type = serializers.SerializerMethodField()
    project_status = serializers.SerializerMethodField()
    delivery_manager = serializers.SerializerMethodField()
    resources = serializers.SerializerMethodField()
    total_amount = serializers.SerializerMethodField()

    client_id = serializers.UUIDField(source="client.id", read_only=True)
    client_name = serializers.CharField(source="client.name", read_only=True)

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
        ]

    def get_project_type(self, obj):
        if obj.project_type:
            return {"id": obj.project_type.id, "name": obj.project_type.name}
        return None

    def get_project_status(self, obj):
        if obj.project_status:
            return {"id": obj.project_status.id, "name": obj.project_status.name}
        return None

    def get_delivery_manager(self, obj):
        if obj.delivery_manager:
            return {
                "id": obj.delivery_manager.id,
                "name": f"{obj.delivery_manager.first_name} {obj.delivery_manager.last_name}",
            }
        return None

    # Resources include cost_per_hour from creation
    
    def get_resources(self, obj):
        standard_hours_per_day = 8
        standard_hours_per_week = 48
        standard_hours_per_month = 160

        resources = obj.resource_requirements.filter(is_deleted=False)
        result = []

        for r in resources:
            per_hour = 0

            if r.billing_type:
                billing_name = r.billing_type.billing_type.lower()
                if billing_name == "hourly":
                    per_hour = r.amount
                elif billing_name == "daily":
                    per_hour = r.amount / standard_hours_per_day
                elif billing_name == "weekly":
                    per_hour = r.amount / standard_hours_per_week
                elif billing_name == "monthly":
                    per_hour = r.amount / standard_hours_per_month
            
            result.append({
                "designation": {
                    "id": r.designation.id,
                    "name": r.designation.name
                } if r.designation else {"id": "", "name": ""},
                "count": r.count,
                "currency": {
                    "id": r.currency.id,
                    "symbol": r.currency.symbol
                } if r.currency else None,
                "billing_type": {
                    "id": r.billing_type.id,
                    "name": r.billing_type.billing_type
                } if r.billing_type else None,

                "cost_per_hour": round(per_hour, 2),
            })

        return result

    def get_total_amount(self, obj):
        total = obj.resource_requirements.filter(is_deleted=False).aggregate(
            total=Sum('amount')
        )['total']
        return round(total, 2) if total else 0.00
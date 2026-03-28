from rest_framework.exceptions import ValidationError
from pulse_app.model.asset import Asset
from pulse_app.model.asset_assigning import Assigning
from pulse_app.model.asset_item import AssetItem
from pulse_app.service.asset_lifecycle_service import log_lifecycle


class AssigningService:
    @staticmethod
    def assign_asset(data):
        asset_item = data["asset_item"]
        if isinstance(asset_item, int):
            asset_item = AssetItem.objects.get(id=asset_item)
        if asset_item.lifecycle_stage != "in_stock":
            raise ValidationError("Asset is already assigned or not available")
        assignment = Assigning.objects.create(
            asset_item=asset_item,
            emp_id=data["emp_id"],
            emp_name=data["emp_name"],
            status="assigned",
            created_by=data.get("created_by", "system")
        )
        asset_item.lifecycle_stage = "deployed"
        asset_item.save()
        log_lifecycle(
            asset_item,
            "deployed",
            data.get("created_by", "system")
        )
        return assignment
    @staticmethod
    def get_all_assignments():
        return Assigning.objects.all()
    @staticmethod
    def update_assignment(assign_id, data):
        assign = Assigning.objects.get(id=assign_id)
        for key, value in data.items():
            setattr(assign, key, value)

        assign.save()
        return assign
    @staticmethod
    def delete_assignment(assign_id):
        Assigning.objects.get(id=assign_id).delete()
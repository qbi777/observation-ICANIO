from rest_framework.exceptions import ValidationError
from pulse_app.model.asset_item import AssetItem
class AssetItemService:
    @staticmethod
    def get_all_asset_items():
        return AssetItem.objects.all()
    @staticmethod
    def get_asset_item_by_id(asset_item_id):
        return AssetItem.objects.get(asset_item_id=asset_item_id)
    @staticmethod
    def update_asset_item(asset_item_id, data):
        item = AssetItem.objects.get(asset_item_id=asset_item_id)
        if "lifecycle_stage" in data:
            raise ValidationError("Lifecycle cannot be updated manually")
        for key, value in data.items():
            setattr(item, key, value)
        item.save()
        return item
    @staticmethod
    def delete_asset_item(asset_item_id):
        AssetItem.objects.get(asset_item_id=asset_item_id).delete()
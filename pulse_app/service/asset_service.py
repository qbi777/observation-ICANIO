from django.db.models import Sum
from django.db import transaction
from rest_framework.exceptions import ValidationError
from pulse_app.model.asset import Asset, Configuration, AssetItem, Assigning, AssetLifecycle
import uuid

def log_lifecycle(asset_item, stage, user):
    AssetLifecycle.objects.create(
        asset_item=asset_item,
        stage=stage,
        changed_by=user
    )
class AssetService:
    @staticmethod
    def create_asset(data):
        return Asset.objects.create(**data)
    @staticmethod
    def get_all_assets():
        return Asset.objects.all()
    @staticmethod
    def get_asset_by_id(asset_id):
        return Asset.objects.get(id=asset_id)
    @staticmethod
    def update_asset(asset_id, data):
        asset = Asset.objects.get(id=asset_id)
        for key, value in data.items():
            setattr(asset, key, value)
        asset.save()
        return asset
    @staticmethod
    def delete_asset(asset_id):
        Asset.objects.get(id=asset_id).delete()
class ConfigurationService:
    @staticmethod
    @transaction.atomic
    def create_configuration(data):
        asset = data["asset"]
        if isinstance(asset, int):
            asset = Asset.objects.get(id=asset)
        new_quantity = data["quantity"]
        existing_quantity = Configuration.objects.filter(asset=asset)\
            .aggregate(total=Sum("quantity"))["total"] or 0
        if existing_quantity + new_quantity > asset.count:
            raise ValidationError(
                f"Total configuration quantity cannot exceed asset count ({asset.count})"
            )
        config = Configuration.objects.create(
            asset=asset,
            configuration=data["configuration"],
            quantity=new_quantity,
            created_by=data.get("created_by", "system")
        )
        for _ in range(new_quantity):
            asset_item = AssetItem.objects.create(
                configuration=config,
                asset_item_id=str(uuid.uuid4()),
                ownership_type=asset.ownership_type,
                lifecycle_stage="in_stock",
                properties=asset.properties,
                created_by=data.get("created_by", "system")
            )
            log_lifecycle(
                asset_item,
                "in_stock",
                data.get("created_by", "system")
            )
        asset.status = "in_stock"
        asset.save()
        return config
    @staticmethod
    def get_configurations():
        return Configuration.objects.all()
    @staticmethod
    def update_configuration(config_id, data):
        config = Configuration.objects.get(id=config_id)
        if "quantity" in data:
            new_quantity = data["quantity"]
            asset = config.asset
            existing_quantity = Configuration.objects.filter(asset=asset)\
                .exclude(id=config_id)\
                .aggregate(total=Sum("quantity"))["total"] or 0
            if existing_quantity + new_quantity > asset.count:
                raise ValidationError(
                    f"Total configuration quantity cannot exceed asset count ({asset.count})"
                )
        for key, value in data.items():
            setattr(config, key, value)
        config.save()
        return config
    @staticmethod
    def delete_configuration(config_id):
        config = Configuration.objects.get(id=config_id)
        if config.asset_items.filter(lifecycle_stage="deployed").exists():
            raise ValidationError("Cannot delete configuration with deployed assets")
        config.delete()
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
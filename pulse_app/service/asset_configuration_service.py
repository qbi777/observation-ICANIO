from django.db.models import Sum
from django.db import transaction
from rest_framework.exceptions import ValidationError
from pulse_app.model.asset import Asset
from pulse_app.model.asset_configuration import Configuration
from pulse_app.model.asset_item import AssetItem
from pulse_app.service.asset_lifecycle_service import log_lifecycle
import uuid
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
from django.db import models
from pulse_app.model.asset import Asset
from pulse_app.model.asset_configuration import Configuration
class AssetItem(models.Model):
    STATUS_CHOICES = [
        ("procured", "Procured"),
        ("in_stock", "In Stock"),
        ("deployed", "Deployed"),
    ]
    configuration = models.ForeignKey(
        Configuration, on_delete=models.CASCADE, related_name="asset_items"
    )
    asset_item_id = models.CharField(max_length=50, unique=True)
    ownership_type = models.CharField(
        max_length=20,
        choices=Asset.OWNERSHIP_CHOICES
    )
    lifecycle_stage = models.CharField(
        max_length=50,
        choices=STATUS_CHOICES,
        default="in_stock"
    )
    properties = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=100)

    def __str__(self):
        return self.asset_item_id
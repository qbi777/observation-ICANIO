from django.db import models
from pulse_app.model.asset import Asset
from pulse_app.model.asset_item import AssetItem
class Assigning(models.Model):
    asset_item = models.ForeignKey(
        AssetItem, on_delete=models.CASCADE, related_name="assignments"
    )

    emp_id = models.CharField(max_length=50)
    emp_name = models.CharField(max_length=100)
    status = models.CharField(
        max_length=50,
        default="Deployed"
    )
    assigned_date = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.emp_name} -> {self.asset_item.asset_item_id}"
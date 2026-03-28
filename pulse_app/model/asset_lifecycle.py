from django.db import models
from pulse_app.model.asset_item import AssetItem
class AssetLifecycle(models.Model):
    asset_item = models.ForeignKey(
        AssetItem,
        on_delete=models.CASCADE,
        related_name="lifecycle_history"
    )
    stage = models.CharField(max_length=50)
    changed_at = models.DateTimeField(auto_now_add=True)
    changed_by = models.CharField(max_length=100)
    def __str__(self):
        return f"{self.asset_item.asset_item_id} - {self.stage}"
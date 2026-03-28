from django.db import models
from pulse_app.model.asset import Asset
class Configuration(models.Model):
    asset = models.ForeignKey(
        Asset, on_delete=models.CASCADE, related_name="configurations"
    )
    configuration = models.CharField(max_length=100)
    quantity = models.IntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=100)
    def __str__(self):
        return f"{self.asset.asset_name} - {self.configuration}"
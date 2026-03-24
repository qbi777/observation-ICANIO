from django.db import models
from pulse_app.model.asset_category import AssetCategory

class Asset(models.Model):
    OWNERSHIP_CHOICES = [
        ("owned", "Owned"),
        ("leased", "Leased"),
        ("rented", "Rented"),
        ("client_owned", "Client-Owned")
    ]
    STATUS_CHOICES = [
        ("procured", "Procured"),
        ("in_stock", "In Stock"),
        ("deployed", "Deployed"),
    ]
    category = models.ForeignKey(
        AssetCategory, 
        on_delete=models.CASCADE, 
        related_name="assets",
        null=True
    )
    asset_name = models.CharField(max_length=100)
    brand = models.CharField(max_length=100)
    count = models.IntegerField()
    ownership_type = models.CharField(
        max_length=20,
        choices=OWNERSHIP_CHOICES,
        default="owned"
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="procured")
    properties = models.JSONField(default=dict) 
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=100)
    def __str__(self):
        return self.asset_name

from django.db import models

class Asset(models.Model):
    CATEGORY_CHOICES = [
        ("TECHNICAL", "Technical Asset"),
        ("GENERAL", "General Asset"),
    ]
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
    asset_name = models.CharField(max_length=100)
    asset_category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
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
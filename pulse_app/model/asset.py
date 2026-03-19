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

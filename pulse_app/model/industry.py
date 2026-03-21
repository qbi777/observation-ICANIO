"""
pulse_app/model/industry.py
 
Lookup table for industry types used across client and project dropdowns.
"""
import uuid
 
from django.db import models
 
 
class Industry(models.Model):
    id         = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name       = models.CharField(max_length=255, unique=True)
    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
 
    class Meta:
        db_table = "industries"
        ordering = ["name"]
        verbose_name        = "Industry"
        verbose_name_plural = "Industries"
 
    def __str__(self):
        return self.name
 
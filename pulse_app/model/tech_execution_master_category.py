# pulse_app/model/tech_execution_master_category.py

import uuid
from django.db import models
from pulse_app.model.user import User

class TechExecutionMasterCategory(models.Model):

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255, unique=True)
    org_id = models.UUIDField()  # <-- Add this
    is_deleted = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="tech_category_created")
    updated_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="tech_category_updated")

    class Meta:
        db_table = "tech_execution_master_category"
        ordering = ["name"]

    def __str__(self):
        return self.name

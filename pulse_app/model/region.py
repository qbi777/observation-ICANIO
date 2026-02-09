import uuid
from django.db import models

class Region(models.Model):
    # Primary Key
    id = models.UUIDField(
        primary_key=True, 
        default=uuid.uuid4, 
        editable=False
    )

    # Basic Info
    name = models.CharField(
        max_length=200, 
        unique=True,
        help_text="e.g., India, Europe"
    )

    class Meta:
        db_table = "regions"

    def __str__(self):
        return self.name
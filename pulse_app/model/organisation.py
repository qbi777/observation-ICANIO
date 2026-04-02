import uuid
from django.db import models

class Organisation(models.Model):
    # Primary Key
    id = models.UUIDField(
        primary_key=True, 
        default=uuid.uuid4, 
        editable=False
    )

    # Basic Info
    name = models.CharField(
        max_length=200, 
        help_text="Legal organisation name"
    )
    contact_email = models.EmailField(
        max_length=255, 
        unique=True  
    )
    
    # Relationships
    region = models.ForeignKey(
        "pulse_app.Region",
        on_delete=models.SET_NULL, 
        db_column='region_id',
        related_name="organisations",
        null=True,
        blank=True
    )
    
    locality = models.CharField(
        max_length=200, 
        help_text="City / Address"
    )

    # Status & Soft Delete
    is_active = models.BooleanField(
        default=True, 
        help_text="Active status"
    )
    is_deleted = models.BooleanField(
        default=False, 
        help_text="Soft delete flag"
    )

    # Audit Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Audit Users
    created_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='created_by_id',
        related_name="org_created"
    )
    updated_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='updated_by_id',
        related_name="org_updated"
    )

    class Meta:
        db_table = "organisations"
        indexes = [
            models.Index(
                fields=["is_deleted", "is_active"],
                name="org_deleted_active_idx",
            ),
        ]

    def __str__(self):
        return self.name
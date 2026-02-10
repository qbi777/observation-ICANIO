import uuid
from django.db import models

class ProjectStatus(models.Model):
    # Primary Key
    id = models.UUIDField(
        primary_key=True, 
        default=uuid.uuid4, 
        editable=False
    )
    organisation = models.ForeignKey(
        "pulse_app.Organisation",   
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="project_statuses"
    )
    
    # Basic Info
    name = models.CharField(
        max_length=200, 
        help_text="e.g., Ongoing, Completed"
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
        related_name="project_statuses_created"
    )
    updated_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='updated_by_id',
        related_name="project_statuses_updated"
    )

    class Meta:
        db_table = "project_status"
        verbose_name = "Project Status"
        verbose_name_plural = "Project Statuses"

    def __str__(self):
        return self.name
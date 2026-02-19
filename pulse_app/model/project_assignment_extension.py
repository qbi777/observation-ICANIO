import uuid
from django.db import models

class ProjectAssignmentExtension(models.Model):
    # Primary Key
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    # Assignment Details
    start_date = models.DateField(null=True, blank=True, help_text="Start date")
    end_date = models.DateField(null=True, blank=True, help_text="End date")
    percentage = models.IntegerField(null=True, blank=True, help_text="Total hours")
    project = models.ForeignKey(
        "pulse_app.Project",
        on_delete=models.SET_NULL,
        db_column='project_id',
        related_name="assignment_extension",
        null=True,
        blank=True
    )
    # Relation to User
    user = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="user_id",
        related_name="assignment_extensions"
    )
    # Soft Delete Column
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
        db_column="created_by_id",
        related_name="assignment_extension_created"
    )
    updated_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="updated_by_id",
        related_name="assignment_extension_updated"
    )

    class Meta:
        db_table = "project_assignment_extension"

    def __str__(self):
        return f"{self.user} ({self.start_date} - {self.end_date})"
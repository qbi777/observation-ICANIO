import uuid
from django.db import models


class ProjectAssignment(models.Model):
    # Primary Key
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    # Foreign Keys - Relations
    organisation = models.ForeignKey(
        "pulse_app.Organisation",
        on_delete=models.SET_NULL,
        db_column='organisation_id',
        related_name="project_assignments",
        null=True,
        blank=True
    )

    project = models.ForeignKey(
        "pulse_app.Project",
        on_delete=models.SET_NULL,
        db_column='project_id',
        related_name="assignments",
        null=True,
        blank=True
    )

    user = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        db_column='user_id',
        related_name="project_assignments",
        null=True,
        blank=True
    )

    designation = models.ForeignKey(
        "pulse_app.Designation",
        on_delete=models.SET_NULL,
        db_column='designation_id',
        related_name="project_assignments",
        null=True,
        blank=True
    )

    project_requirement = models.ForeignKey(
        "pulse_app.ProjectResourceRequirement",
        on_delete=models.SET_NULL,
        db_column='project_requirement_id',
        related_name="assignments",
        null=True,
        blank=True,
        help_text="Link to requirement — for % auto-fill"
    )

    start_date = models.DateField(
        null=True,
        blank=True,
        help_text="Allocation start date"
    )

    end_date = models.DateField(
        null=True,
        blank=True,
        help_text="Allocation end date"
    )

    extension_start_date = models.DateField(
        null=True,
        blank=True,
        help_text="Upcoming extension start — NULL if not set"
    )

    extension_end_date = models.DateField(
        null=True,
        blank=True,
        help_text="Upcoming extension end — NULL if not set"
    )

    # Status
    is_active = models.BooleanField(
        default=True,
        help_text="Active status"
    )

    # Soft Delete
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
        related_name="assignment_created"
    )

    updated_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='updated_by_id',
        related_name="assignment_updated"
    )

    class Meta:
        db_table = "project_assignments"

    def __str__(self):
        return f"{self.user} - {self.project} ({self.designation})"
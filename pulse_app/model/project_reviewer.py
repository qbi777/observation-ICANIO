import uuid
from django.db import models


class ProjectReviewer(models.Model):

    # Primary Key
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    # Foreign Key - Project
    project = models.ForeignKey(
        "pulse_app.Project",
        on_delete=models.CASCADE,
        db_column="project_id",
        related_name="project_reviewers"
    )

    # Tech Execution (Tech Lead)
    tech_execution = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="tech_execution_id",
        related_name="tech_execution_reviews"
    )

    # Project Execution (Delivery Manager)
    project_execution = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="project_execution_id",
        related_name="project_execution_reviews"
    )

    # DevOps
    devops = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="devops_id",
        related_name="devops_reviews"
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
        related_name="project_reviewer_created"
    )

    updated_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="updated_by_id",
        related_name="project_reviewer_updated"
    )

    class Meta:
        db_table = "project_reviewer"

    def __str__(self):
        return str(self.project.name)

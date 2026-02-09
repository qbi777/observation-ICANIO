import uuid
from django.db import models

#weights add this fields ->  0 not applicable, 1 very low, 2 low, 3 medium, 4 high, 5 - very high
#metrix - masterdata ->
#commands -> string

class ProjectScore(models.Model):
    # Primary Key
    id = models.UUIDField(
        primary_key=True, 
        default=uuid.uuid4, 
        editable=False
    )

    # Relationship - One score per project
    project = models.OneToOneField(
        "pulse_app.Project",
        on_delete=models.CASCADE,
        db_column='project_id',
        related_name="score"
    )

    # Scoring Metrics
    technical_score = models.IntegerField(
        help_text="Technical quality score"
    )
    execution_score = models.IntegerField(
        help_text="Delivery execution score"
    )
    devops_score = models.IntegerField(
        help_text="DevOps maturity score"
    )
   
    # Status & Soft Delete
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
        related_name="scores_created"
    )
    updated_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='updated_by_id',
        related_name="scores_updated"
    )

    class Meta:
        db_table = "project_scores"
        verbose_name = "Project Score"
        verbose_name_plural = "Project Scores"

    def __str__(self):
        return f"Score for {self.project.name}"

    @property
    def total_score(self):
        """Calculates the sum of all scores."""
        return self.technical_score + self.execution_score + self.devops_score
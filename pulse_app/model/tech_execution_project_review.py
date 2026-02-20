# pulse_app/model/tech_execution_project_review.py

import uuid
from django.db import models
from pulse_app.model.project import Project
from pulse_app.model.user import User
from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric
from django.conf import settings

# ─────────────────────────────────────────────────────────────────────────────
# pulse_app/model/tech_execution_project_review.py  (UPDATED)
# Changes:
#   - Added `month` CharField to TechExecutionProjectReview
#   (reviewer FK already exists)
# ─────────────────────────────────────────────────────────────────────────────

class TechExecutionProjectReview(models.Model):
    MONTH_CHOICES = [
        ("January", "January"), ("February", "February"), ("March", "March"),
        ("April", "April"), ("May", "May"), ("June", "June"),
        ("July", "July"), ("August", "August"), ("September", "September"),
        ("October", "October"), ("November", "November"), ("December", "December"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    org_id = models.UUIDField()
    project = models.ForeignKey(
        "pulse_app.Project", on_delete=models.CASCADE, related_name="tech_reviews"
    )
    master_metric = models.ForeignKey(
        "pulse_app.TechExecutionMasterMetric",
        on_delete=models.CASCADE, related_name="project_reviews"
    )
    score = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    score_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    comments = models.TextField(null=True, blank=True)
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="tech_reviews_done"
    )

    # ── NEW FIELD ─────────────────────────────────────────────────────────────
    month = models.CharField(
        max_length=20, choices=MONTH_CHOICES, null=True, blank=True
    )
    # ─────────────────────────────────────────────────────────────────────────

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="tech_review_created"
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="tech_review_updated"
    )
    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "tech_execution_project_review"
        # Each metric can only have ONE review per month per project
        unique_together = ("project", "master_metric", "month")

    def __str__(self):
        return f"{self.project.name} - {self.master_metric.sub_category} - {self.month}"
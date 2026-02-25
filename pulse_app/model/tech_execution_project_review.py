# pulse_app/model/tech_execution_project_review.py
"""
UPDATED MODEL — adds weightage FK (TechWeightage).
Replace your existing tech_execution_project_review.py with this.

New field:  weightage (FK to TechWeightage, nullable — null when not yet reviewed)

score_percentage is now calculated as:
    (weightage.value / scoring_criteria) × metric_percentage
    e.g. value=4, criteria=5, metric_pct=10  →  (4/5)×10 = 8.0%
"""

import uuid
from django.db import models
from django.conf import settings

MONTH_CHOICES = [
    ("January", "January"), ("February", "February"), ("March", "March"),
    ("April", "April"), ("May", "May"), ("June", "June"),
    ("July", "July"), ("August", "August"), ("September", "September"),
    ("October", "October"), ("November", "November"), ("December", "December"),
]


class TechExecutionProjectReview(models.Model):

    id            = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    org_id        = models.UUIDField()
    project       = models.ForeignKey(
        "pulse_app.Project", on_delete=models.CASCADE,
        related_name="tech_execution_reviews"
    )
    master_metric = models.ForeignKey(
        "pulse_app.TechExecutionMasterMetric", on_delete=models.CASCADE,
        related_name="project_reviews"
    )

    # ── NEW: reviewer picks this from the dropdown ────────────────────────────
    weightage     = models.ForeignKey(
        "pulse_app.TechWeightage", on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="tech_reviews"
    )
    # ─────────────────────────────────────────────────────────────────────────

    month            = models.CharField(max_length=20, choices=MONTH_CHOICES, null=True, blank=True)
    year             = models.IntegerField(null=True, blank=True)

    # score fields — all calculated, never entered manually by reviewer
    score            = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    score_percentage = models.DecimalField(max_digits=6, decimal_places=2, default=0)

    comments         = models.TextField(null=True, blank=True)
    reviewer         = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="tech_reviews_as_reviewer"
    )
    created_by       = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="tech_review_created"
    )
    created_at       = models.DateTimeField(auto_now_add=True)
    updated_by       = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="tech_review_updated"
    )
    updated_at       = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("project", "master_metric", "month", "year")

    def __str__(self):
        return f"{self.project} | {self.master_metric} | {self.month} {self.year}"
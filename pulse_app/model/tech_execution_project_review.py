# pulse_app/model/tech_execution_project_review.py
import uuid
from datetime import datetime
from django.db import models
from django.conf import settings


class TechExecutionProjectReview(models.Model):

    MONTH_CHOICES = [
        ("January","January"),("February","February"),("March","March"),
        ("April","April"),("May","May"),("June","June"),
        ("July","July"),("August","August"),("September","September"),
        ("October","October"),("November","November"),("December","December"),
    ]

    id            = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    org_id        = models.UUIDField()
    project       = models.ForeignKey("pulse_app.Project", on_delete=models.CASCADE,
                                      related_name="tech_reviews")
    master_metric = models.ForeignKey("pulse_app.TechExecutionMasterMetric",
                                      on_delete=models.CASCADE,
                                      related_name="project_reviews")
    weightage     = models.ForeignKey("pulse_app.TechWeightage",
                                      on_delete=models.SET_NULL,
                                      null=True, blank=True,
                                      related_name="tech_reviews")

    # ── Live fields (updated whenever reviewer submits a score) ───────────────
    score            = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    score_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    comments         = models.TextField(null=True, blank=True)

    # ── Period ────────────────────────────────────────────────────────────────
    month = models.CharField(max_length=20, choices=MONTH_CHOICES, null=True, blank=True)
    year  = models.IntegerField(default=datetime.now().year)

    # ── SNAPSHOT (written ONCE at row creation time, never updated) ───────────
    # Purpose: audit integrity. If the org later renames the category,
    # changes metric_percentage, or deletes this metric entirely, this review
    # row still shows what the structure looked like when it was created.
    snapshot_category_name     = models.CharField(
        max_length=255, null=True, blank=True,
        help_text="Category name at the time this review row was created"
    )
    snapshot_sub_category      = models.CharField(
        max_length=255, null=True, blank=True,
        help_text="Metric sub_category at the time this review row was created"
    )
    snapshot_metric_percentage = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        help_text="metric_percentage value at the time this review row was created"
    )
    snapshot_scoring_criteria  = models.IntegerField(
        null=True, blank=True,
        help_text="scoring_criteria value at the time this review row was created"
    )

    # ── Audit fields ──────────────────────────────────────────────────────────
    reviewer   = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                   null=True, related_name="tech_reviews_done")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                   null=True, related_name="tech_review_created")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                   null=True, related_name="tech_review_updated")
    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table      = "tech_execution_project_review"
        unique_together = ("project", "master_metric", "month", "year")
        indexes = [
            models.Index(fields=["project", "month", "year"]),
            models.Index(fields=["is_deleted", "project"]),
        ]

    def __str__(self):
        name = self.snapshot_sub_category or str(self.master_metric_id)
        return f"{self.project.name} — {name} — {self.month} {self.year}"
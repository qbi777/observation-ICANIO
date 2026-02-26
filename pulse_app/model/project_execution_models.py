# ─────────────────────────────────────────────────────────────────────────────
# pulse_app/model/project_execution_models.py  (UPDATED)
# Changes:
#   - Added `reviewer` FK to ProjectExecutionReview
#   - Added `month` CharField to ProjectExecutionReview
# ─────────────────────────────────────────────────────────────────────────────

import uuid
from django.db import models
from django.conf import settings


class ProjectExecutionCategory(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    org_id = models.UUIDField()
    name = models.CharField(max_length=255)
    weight_percentage = models.DecimalField(max_digits=5, decimal_places=2)
    is_deleted = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="pe_category_created"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="pe_category_updated"
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name


class ProjectExecutionOutcome(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    org_id = models.UUIDField()
    category = models.ForeignKey(
        ProjectExecutionCategory, on_delete=models.CASCADE, related_name="outcomes"
    )
    name = models.CharField(max_length=255)
    weight_percentage = models.DecimalField(max_digits=5, decimal_places=2)
    is_deleted = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="pe_outcome_created"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="pe_outcome_updated"
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name


class ProjectExecutionSubOutcome(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    org_id = models.UUIDField()
    outcome = models.ForeignKey(
        ProjectExecutionOutcome, on_delete=models.CASCADE, related_name="sub_outcomes"
    )
    name = models.CharField(max_length=255)
    weight_percentage = models.DecimalField(max_digits=5, decimal_places=2)
    is_deleted = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="pe_sub_outcome_created"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="pe_sub_outcome_updated"
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

# pulse_app/model/project_execution_models.py  (ProjectExecutionReview only — merge into your existing file)
import uuid
from django.db import models
from django.conf import settings


class ProjectExecutionReview(models.Model):

    STATUS_CHOICES = (("yes", "Yes"), ("no", "No"))
    MONTH_CHOICES  = [
        ("January","January"),("February","February"),("March","March"),
        ("April","April"),("May","May"),("June","June"),
        ("July","July"),("August","August"),("September","September"),
        ("October","October"),("November","November"),("December","December"),
    ]

    id          = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    org_id      = models.UUIDField()
    project     = models.ForeignKey("pulse_app.Project", on_delete=models.CASCADE,
                                    related_name="project_execution_reviews")

    # ── FK references (still kept for DB integrity) ───────────────────────────
    category    = models.ForeignKey("pulse_app.ProjectExecutionCategory",
                                    on_delete=models.CASCADE)
    outcome     = models.ForeignKey("pulse_app.ProjectExecutionOutcome",
                                    on_delete=models.CASCADE)
    sub_outcome = models.ForeignKey("pulse_app.ProjectExecutionSubOutcome",
                                    on_delete=models.CASCADE, null=True, blank=True)

    # ── Live fields ───────────────────────────────────────────────────────────
    status         = models.CharField(max_length=10, choices=STATUS_CHOICES, null=True, blank=True)
    score          = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    weighted_score = models.DecimalField(max_digits=6, decimal_places=4, default=0)
    comments       = models.TextField(null=True, blank=True)

    # ── Period ────────────────────────────────────────────────────────────────
    month = models.CharField(max_length=20, choices=MONTH_CHOICES, null=True, blank=True)
    year  = models.IntegerField(null=True, blank=True)

    # ── SNAPSHOT (written ONCE at row creation time, never updated) ───────────
    # Even if the org renames "QA" to "Quality", or removes a sub-outcome,
    # this review row still accurately describes what was being reviewed.
    snapshot_category_name    = models.CharField(
        max_length=255, null=True, blank=True,
        help_text="Category name at the time this review row was created"
    )
    snapshot_outcome_name     = models.CharField(
        max_length=255, null=True, blank=True,
        help_text="Outcome name at the time this review row was created"
    )
    snapshot_sub_outcome_name = models.CharField(
        max_length=255, null=True, blank=True,
        help_text="Sub-outcome name at creation time. Null if no sub-outcomes."
    )
    snapshot_weight_percentage = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        help_text="weight_percentage from sub_outcome (if exists) or outcome, at creation time"
    )

    # ── Audit ─────────────────────────────────────────────────────────────────
    reviewer   = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                   null=True, blank=True, related_name="pe_reviews_as_reviewer")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("project", "outcome", "sub_outcome", "month", "year")

    def __str__(self):
        return f"{self.project} | {self.snapshot_outcome_name or self.outcome_id} | {self.month} {self.year}"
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


class ProjectExecutionReview(models.Model):
    STATUS_CHOICES = (
        ("yes", "Yes"),
        ("no", "No"),
    )

    MONTH_CHOICES = [
        ("January", "January"), ("February", "February"), ("March", "March"),
        ("April", "April"), ("May", "May"), ("June", "June"),
        ("July", "July"), ("August", "August"), ("September", "September"),
        ("October", "October"), ("November", "November"), ("December", "December"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    org_id = models.UUIDField()
    project = models.ForeignKey(
        "pulse_app.Project", on_delete=models.CASCADE,
        related_name="project_execution_reviews"
    )
    category = models.ForeignKey(ProjectExecutionCategory, on_delete=models.CASCADE)
    outcome = models.ForeignKey(ProjectExecutionOutcome, on_delete=models.CASCADE)
    sub_outcome = models.ForeignKey(
        ProjectExecutionSubOutcome, on_delete=models.CASCADE,
        null=True, blank=True
    )

    # ── NEW FIELDS ────────────────────────────────────────────────────────────
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="pe_reviews_as_reviewer"
    )
    month = models.CharField(
        max_length=20, choices=MONTH_CHOICES, null=True, blank=True
    )
    # ─────────────────────────────────────────────────────────────────────────

    status = models.CharField(max_length=10, choices=STATUS_CHOICES, null=True, blank=True)
    score = models.DecimalField(max_digits=3, decimal_places=1, default=0)
    weighted_score = models.DecimalField(max_digits=6, decimal_places=4, default=0)
    comments = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        # Each outcome/sub_outcome can only have ONE review per month per project
        unique_together = ("project", "outcome", "sub_outcome", "month")

    def __str__(self):
        return f"{self.project} | {self.outcome} | {self.month}"


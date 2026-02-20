import uuid
from django.db import models
from django.conf import settings


# ─────────────────────────────────────────────────────────────────────────────
# pulse_app/model/devops_models.py  (UPDATED)
# Changes:
#   - Added `reviewer` FK to DevOpsReview
#   - Added `month` CharField to DevOpsReview
# ─────────────────────────────────────────────────────────────────────────────

class Checklist(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    org_id = models.UUIDField()
    checklist = models.CharField(max_length=255)
    scores = models.FloatField(default=10)
    is_deleted = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="devops_checklist_created"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="devops_checklist_updated"
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "devops_checklist"
        ordering = ["created_at"]

    def __str__(self):
        return self.checklist


class DevOpsReview(models.Model):
    STATUS_CHOICES = (
        ("Yes", "Yes"),
        ("No", "No"),
    )

    MONTH_CHOICES = [
        ("January", "January"), ("February", "February"), ("March", "March"),
        ("April", "April"), ("May", "May"), ("June", "June"),
        ("July", "July"), ("August", "August"), ("September", "September"),
        ("October", "October"), ("November", "November"), ("December", "December"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    org_id = models.UUIDField()
    audit_item = models.TextField()
    status = models.CharField(max_length=3, choices=STATUS_CHOICES, null=True, blank=True)
    actual_score = models.FloatField(default=0)
    comment = models.TextField(blank=True, null=True)
    checklist = models.ForeignKey(
        Checklist, on_delete=models.CASCADE, related_name="devops_reviews"
    )
    project = models.ForeignKey(
        "pulse_app.Project", on_delete=models.CASCADE, related_name="devops_reviews"
    )

    # ── NEW FIELDS ────────────────────────────────────────────────────────────
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="devops_reviews_as_reviewer"
    )
    month = models.CharField(
        max_length=20, choices=MONTH_CHOICES, null=True, blank=True
    )
    # ─────────────────────────────────────────────────────────────────────────

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="devops_review_created"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="devops_review_updated"
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "devops_review"
        # Each audit_item can only have ONE review per month per project
        unique_together = ("project", "checklist", "audit_item", "month")

    def __str__(self):
        return f"{self.project} - {self.audit_item}"


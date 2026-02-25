import uuid
from django.db import models
from django.conf import settings
# ─────────────────────────────────────────────────────────────────────────────
# pulse_app/model/devops_models.py  (UPDATED WITH YEAR)
# Changes:
#   - Added `reviewer` FK to DevOpsReview
#   - Added `month` CharField to DevOpsReview
#   - Added `year` IntegerField to DevOpsReview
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

# pulse_app/model/devops_audit_item_master.py
"""
Master table for DevOps audit items.
Stores the template list of audit items per checklist.
No project, no month, no year — pure master data.
Populated by sync_devops_execution from CSV.
Used by initialize_devops_execution_reviews to create per-project review rows.
"""

import uuid
from django.db import models
from django.conf import settings


class DevOpsAuditItemMaster(models.Model):

    id         = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    org_id     = models.UUIDField()
    checklist  = models.ForeignKey(
        "pulse_app.Checklist",
        on_delete=models.CASCADE,
        related_name="master_audit_items"
    )
    audit_item = models.TextField()
    is_deleted = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="devops_audit_master_created"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="devops_audit_master_updated"
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table     = "devops_audit_item_master"
        unique_together = ("checklist", "audit_item")
        ordering     = ["checklist", "created_at"]

    def __str__(self):
        return f"{self.checklist.checklist} → {self.audit_item[:60]}"
    
    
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
    year = models.IntegerField(
        null=True, blank=True,
        help_text="Year for the review (e.g., 2024, 2025)"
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
        # Each audit_item can only have ONE review per project/month/year
        unique_together = ("project", "checklist", "audit_item", "month", "year")

    def __str__(self):
        return f"{self.project} - {self.audit_item}"
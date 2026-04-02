# pulse_app/model/project_consolidation.py

import uuid
from django.db import models
from django.conf import settings


class ProjectConsolidation(models.Model):
    MONTH_CHOICES = [
        ("January", "January"), ("February", "February"), ("March", "March"),
        ("April", "April"), ("May", "May"), ("June", "June"),
        ("July", "July"), ("August", "August"), ("September", "September"),
        ("October", "October"), ("November", "November"), ("December", "December"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    org_id = models.UUIDField()

    project = models.ForeignKey(
        "pulse_app.Project",
        on_delete=models.CASCADE,
        related_name="consolidations"
    )

    month = models.CharField(max_length=20, choices=MONTH_CHOICES)

    # ── Summary ───────────────────────────────────────────────────────────────
    summary = models.TextField(null=True, blank=True)

    # ── Technical Execution ───────────────────────────────────────────────────
    technical_score  = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    technical_target = models.DecimalField(max_digits=5, decimal_places=2, default=0)

    # ── Project Execution ─────────────────────────────────────────────────────
    execution_score  = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    execution_target = models.DecimalField(max_digits=5, decimal_places=2, default=0)

    # ── DevOps Execution ──────────────────────────────────────────────────────
    devops_score  = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    devops_target = models.DecimalField(max_digits=5, decimal_places=2, default=0)

    # ── Audit ─────────────────────────────────────────────────────────────────
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="consolidation_created"
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="consolidation_updated"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_deleted = models.BooleanField(default=False)

    class Meta:
        db_table = "project_consolidation"
        # One consolidation record per project per month
        unique_together = ("project", "month")
        ordering = ["month"]

    indexes = [
        models.Index(
            fields=["project"],
            name="idx_pc_project",
        ),
        models.Index(
            fields=["project", "month"],
            name="idx_pc_project_month",  # ✅ 22 chars — OK
        ),
        models.Index(
            fields=["org_id"],
            name="idx_pc_org",
        ),
        models.Index(
            fields=["org_id", "month"],
            name="idx_pc_org_month",
        ),
        models.Index(
            fields=["is_deleted"],
            name="idx_pc_deleted",
        ),
    ]

    def __str__(self):
        return f"{self.project.name} | {self.month}"
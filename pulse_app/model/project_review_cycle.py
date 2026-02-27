# pulse_app/model/project_review_cycle.py

import uuid
from django.db import models
from django.conf import settings


class ProjectReviewCycle(models.Model):

    REVIEW_TYPE_CHOICES = [
        ("tech",    "Tech Execution"),
        ("project", "Project Execution"),
        ("devops",  "DevOps Execution"),
    ]

    STATUS_CHOICES = [
        ("pending",   "Pending"),    # month opened, no scores yet
        ("in_progress", "In Progress"),  # some scores given
        ("completed", "Completed"),  # all scores submitted
    ]

    MONTH_CHOICES = [
        ("January", "January"), ("February", "February"), ("March", "March"),
        ("April", "April"),     ("May", "May"),           ("June", "June"),
        ("July", "July"),       ("August", "August"),     ("September", "September"),
        ("October", "October"), ("November", "November"), ("December", "December"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    project = models.ForeignKey(
        "pulse_app.Project",
        on_delete=models.CASCADE,
        related_name="review_cycles"
    )
    org_id = models.UUIDField()

    review_type = models.CharField(max_length=20, choices=REVIEW_TYPE_CHOICES)
    month       = models.CharField(max_length=20, choices=MONTH_CHOICES)
    year        = models.IntegerField()

    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default="pending"
    )

    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="review_cycles"
    )
    reviewer_name = models.CharField(max_length=255, null=True, blank=True)

    # Scores summary — updated when cycle is completed
    total_score     = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    total_possible  = models.DecimalField(max_digits=6, decimal_places=2, default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "project_review_cycle"
        # One cycle per project + review_type + month + year
        unique_together = ("project", "review_type", "month", "year")
        ordering = ["-year", "month"]

    def __str__(self):
        return f"{self.project.name} | {self.review_type} | {self.month} {self.year} | {self.status}"
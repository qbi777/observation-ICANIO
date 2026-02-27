# pulse_app/model/tech_weightage.py
"""
Org-specific weightage dropdown for Tech Execution reviews.
Reviewer picks one of these when submitting a review score.

Values are fixed (0-5 scale) but the label is org-configurable.
Seeded automatically per org on first use via get_or_create_defaults().
"""

import uuid
from django.db import models
from django.conf import settings


class TechWeightage(models.Model):

    id         = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    org_id     = models.UUIDField(db_index=True)
    label      = models.CharField(max_length=100)   # e.g. "Mostly Clean"
    value      = models.IntegerField()               # 0, 1, 2, 3, 4, 5
    is_deleted = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="tech_weightage_created"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="tech_weightage_updated"
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table        = "tech_weightage"
        unique_together = ("org_id", "value")          # one row per value per org
        ordering        = ["value"]

    def __str__(self):
        return f"{self.value} – {self.label}"


# ── Default seed data ─────────────────────────────────────────────────────────
WEIGHTAGE_DEFAULTS = [
    (0, "No Standard"),
    (1, "Poor"),
    (2, "Some Violations"),
    (3, "Decent"),
    (4, "Mostly Clean"),
    (5, "Fully Adhered"),
]


def get_or_create_defaults(org_id):
    """
    Called by the GET weightage list API.
    Ensures the 6 default rows exist for this org.
    Safe to call multiple times (idempotent).
    """
    for value, label in WEIGHTAGE_DEFAULTS:
        TechWeightage.objects.get_or_create(
            org_id=org_id,
            value=value,
            defaults={"label": label, "is_deleted": False},
        )
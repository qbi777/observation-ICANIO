# pulse_app/model/tech_execution_master_metric.py

import uuid
from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from pulse_app.model.user import User
from pulse_app.model.tech_execution_master_category import TechExecutionMasterCategory

class TechExecutionMasterMetric(models.Model):

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    org_id = models.UUIDField()  # <-- Add this
    category = models.ForeignKey(TechExecutionMasterCategory, on_delete=models.CASCADE, related_name="metrics")
    sub_category = models.CharField(max_length=255)

    metric_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Contribution percentage within category"
    )

    weight_percentage = models.IntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(3)],
        help_text="Weight scale (0-3)"
    )

    scoring_criteria = models.IntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(5)],
        help_text="Scoring range (0-5)"
    )

    is_deleted = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="tech_metric_created")
    updated_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="tech_metric_updated")

    class Meta:
        db_table = "tech_execution_master_metric"
        ordering = ["category", "sub_category"]
        unique_together = ("category", "sub_category")

    def __str__(self):
        return f"{self.category.name} - {self.sub_category}"

import uuid
from django.db import models

class BillingType(models.Model):

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    billing_type = models.CharField(
        max_length=50,
        unique=True,
        help_text="Billing type (e.g., hourly, monthly, day)"
    )

    # Soft Delete
    is_deleted = models.BooleanField(default=False)

    # Audit
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    created_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="created_by_id",
        related_name="billing_type_created"
    )

    modified_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="modified_by_id",
        related_name="billing_type_modified"
    )

    class Meta:
        db_table = "billing_type_master"

    def __str__(self):
        return self.billing_type
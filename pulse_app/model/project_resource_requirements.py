import uuid
from django.db import models
from pulse_app.model.currency import Currency

class ProjectResourceRequirement(models.Model):
    # Primary Key
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )
    
    # Foreign Keys - Relations
    organisation = models.ForeignKey(
        "pulse_app.Organisation",
        on_delete=models.SET_NULL,
        db_column='organisation_id',
        related_name="resource_requirements",
        null=True,
        blank=True
    )
    
    project = models.ForeignKey(
        "pulse_app.Project",
        on_delete=models.SET_NULL,
        db_column='project_id',
        related_name="resource_requirements",
        null=True,
        blank=True
    )
    
    designation = models.ForeignKey(
        "pulse_app.Designation",
        on_delete=models.SET_NULL,
        db_column='designation_id',
        related_name="resource_requirements",
        null=True,
        blank=True
    )
    
    # Resource Details
    count = models.IntegerField(
        default=0,
        help_text="Number of resources required"
    )
    
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Amount per resource"
    )
    # NEW FIELD → is_billable
    is_billable = models.BooleanField(
        default=True,
        help_text="Is this resource billable or not"
    )

    # NEW FIELD → billing_type (FK)
    billing_type = models.ForeignKey(
        "pulse_app.BillingType",
        on_delete=models.SET_NULL,
        db_column='billing_type_id',
        related_name="resource_requirements",
        null=True,
        blank=True,
        help_text="Billing type reference (Hourly / Monthly / Day)"
    )

    percentage = models.IntegerField(
        null=True,
        blank=True,
        help_text="Required allocation % for this designation (e.g. 100)"
    )

    experience = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True,
        help_text="Minimum experience required in years (e.g. 2.5)"
    )

    currency = models.ForeignKey(
        "pulse_app.Currency",
        on_delete=models.SET_NULL,
        db_column='currency_id',
        related_name="resource_requirements",
        null=True,
        blank=True,
        help_text="Currency reference"
    )
    
    # NEW FIELD → cost_per_hour
    cost_per_hour = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Cost per hour for the resource"

    )

    # Soft Delete
    is_deleted = models.BooleanField(
        default=False,
        help_text="Soft delete flag"
    )
    
    # Audit Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    # Audit Users
    created_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='created_by_id',
        related_name="resource_requirement_created"
    )
    
    modified_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='modified_by_id',
        related_name="resource_requirement_modified"
    )
    
    class Meta:
        db_table = "project_resource_requirements"
    
    def __str__(self):
        return f"{self.project} - {self.designation} ({self.count})"
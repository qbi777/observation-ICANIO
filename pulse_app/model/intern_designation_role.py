import uuid
from django.db import models

class InternDesignationRole(models.Model):
    # Primary Key
    id = models.UUIDField(
        primary_key=True, 
        default=uuid.uuid4, 
        editable=False
    )
    organisation = models.ForeignKey(
        "pulse_app.Organisation",   
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="intern_designations"
    )
    name = models.CharField(
        max_length=200, 
        help_text="Designation name (e.g., SDE Intern, DevOps Intern)",
        unique=True
    )


    is_deleted = models.BooleanField(
        default=False, 
        help_text="Soft delete flag"
    )

    # Audit Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Audit Users (Foreign Keys)
    created_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='created_by_id',
        related_name="Intern_designations_created"
    )
    updated_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='updated_by_id',
        related_name="Intern_designations_updated"
    )

    class Meta:
        db_table = "intern_designation_roles"
        verbose_name = "Designation"
        verbose_name_plural = "Designations"

    def __str__(self):
        return self.name
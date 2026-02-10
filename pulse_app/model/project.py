import uuid
from django.db import models

class Project(models.Model):
    # Primary Key
    id = models.UUIDField(
        primary_key=True, 
        default=uuid.uuid4, 
        editable=False
    )

    # Basic Info
    name = models.CharField(
        max_length=200, 
        help_text="Project name"
    )
    start_date = models.DateField()
    end_date = models.DateField(
        null=True, 
        blank=True
    )

    # Foreign Keys - Relations
    client = models.ForeignKey(
        "pulse_app.Client",
        on_delete=models.SET_NULL,
        db_column='client_id',
        related_name="projects",
        null=True,
        blank=True
    )
    organization = models.ForeignKey(
        "pulse_app.Organisation",
        on_delete=models.SET_NULL,
        db_column='org_id',
        related_name="projects",
        null=True,
        blank=True
    )
    project_scope = models.TextField(null=True, blank=True)
    project_description=models.TextField(null=True, blank=True)
    project_type = models.ForeignKey(
        "pulse_app.ProjectType",  
        on_delete=models.SET_NULL,
        db_column='project_type_id',
        related_name="projects",
        null=True,
        blank=True
    )
    project_status = models.ForeignKey(
        "pulse_app.ProjectStatus",  
        on_delete=models.SET_NULL,
        db_column='project_status_id',
        related_name="projects",
        null=True,
        blank=True
    )
    delivery_manager = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='delivery_manager_id',
        related_name="managed_projects"
    )

    # Status & Soft Delete
    is_active = models.BooleanField(
        default=True, 
        help_text="Active status"
    )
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
        related_name="project_created"
    )
    updated_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='updated_by_id',
        related_name="project_updated"
    )

    reviewer = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="reviewer_id",
        related_name="reviewed_projects"
    )

    class Meta:
        db_table = "projects"

    def __str__(self):
        return self.name
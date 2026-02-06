import uuid
from django.db import models

class Project(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    name = models.CharField(max_length=200)
    status = models.CharField(max_length=20)
    type = models.CharField(max_length=10)

    is_active = models.BooleanField(default=True)
    
    client = models.ForeignKey(
        "pulse_app.Client",
        on_delete=models.CASCADE,
        related_name="projects"
    )

    organization = models.ForeignKey(
        "pulse_app.Organisation",
        on_delete=models.CASCADE,
        related_name="projects"
    )

    delivery_manager = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="managed_projects"
    )

    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    created_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="project_created"
    )
    updated_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="project_updated"
    )

    class Meta:
        db_table = "projects"

    def __str__(self):
        return self.name

import uuid
from django.db import models

class Client(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    name = models.CharField(max_length=200)
    industry = models.CharField(max_length=100)
    contact_email = models.EmailField(max_length=255)
    region = models.CharField(max_length=100)


    organization = models.ForeignKey(
        "pulse_app.Organisation",
        on_delete=models.CASCADE,
        db_column='organization_id',
        related_name="clients"
    )

    managed_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='managed_by_id',
        related_name="managed_clients"
    )

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    created_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='created_by_id',
        related_name="client_created"
    )
    updated_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='updated_by_id',
        related_name="client_updated"
    )

    class Meta:
        db_table = "clients"

    def __str__(self):
        return self.name

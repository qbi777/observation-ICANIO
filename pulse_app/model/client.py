import uuid
from django.db import models

class Client(models.Model):
    # Primary Key
    id = models.UUIDField(
        primary_key=True, 
        default=uuid.uuid4, 
        editable=False
    )

    # Basic Info
    name = models.CharField(max_length=200, help_text="Client legal name")
    contact_email = models.EmailField(max_length=255)
    locality = models.CharField(max_length=200, help_text="City / Address")
    contact_person = models.CharField(max_length=100, help_text="Primary contact name")
    phone=models.CharField(max_length=50, help_text="Contact phone number")
    # Foreign Keys
    organization = models.ForeignKey(
        "pulse_app.Organisation",
        on_delete=models.SET_NULL,
        db_column='organization_id',
        related_name="clients",
        null=True,
        blank=True
    )
    
    # New Region Relation
    region = models.ForeignKey(
        "pulse_app.Region",  
        db_index=True,
        on_delete=models.SET_NULL, # Protect prevents deleting regions with active clients
        db_column='region_id',
        related_name="clients",
        null=True,
        blank=True
    )

    managed_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='managed_by',
        related_name="managed_clients",
        help_text="Delivery Manager"
    )

    
    industry = models.ForeignKey(
     'Industry',
    to_field='id',           # references industries.id (UUID)
    db_column='industries', # column in clients table
    on_delete=models.SET_NULL,
    null=True,
    blank=True,
    related_name='clients'
    
    )



    # Status / Flags
    is_active = models.BooleanField(default=True)
    is_deleted = models.BooleanField(default=False)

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
        
        ordering = ['-created_at']

    def __str__(self):
        return self.name
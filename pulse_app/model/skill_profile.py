import uuid
from django.db import models


class SkillSet(models.Model):
    # Primary Key
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )
    
    # Foreign Key - User
    user = models.OneToOneField(
        "pulse_app.User",
        on_delete=models.CASCADE,
        db_column='user_id',
        related_name="skillset",
        null=True,
        blank=True
    )
    
    # Skills - storing as text fields
    primary_skills = models.TextField(
        null=True,
        blank=True,
        help_text="Primary skills (comma-separated or JSON)"
    )
    
    secondary_skills = models.TextField(
        null=True,
        blank=True,
        help_text="Secondary skills (comma-separated or JSON)"
    )
    
    other_skills = models.TextField(
        null=True,
        blank=True,
        help_text="Other skills (comma-separated or JSON)"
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
        related_name="skillset_created"
    )
    
    updated_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='updated_by_id',
        related_name="skillset_updated"
    )
    
    class Meta:
        db_table = "skillsets"
    
    def __str__(self):
        return f"SkillSet - {self.user}"


class Certification(models.Model):
    # Primary Key
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )
    
    # Foreign Key - User
    user = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.CASCADE,
        db_column='user_id',
        related_name="certifications",
        null=True,
        blank=True
    )
    
    # Certification Details
    certification_name = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        help_text="Name of the certification"
    )
    
    year_of_completion = models.IntegerField(
        null=True,
        blank=True,
        help_text="Year when certification was completed"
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
        related_name="certification_created"
    )
    
    updated_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='updated_by_id',
        related_name="certification_updated"
    )
    
    class Meta:
        db_table = "certifications"
    
    def __str__(self):
        return f"{self.user} - {self.certification_name} ({self.year_of_completion})"
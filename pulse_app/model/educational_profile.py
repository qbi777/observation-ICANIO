# pulse_app/model/educational_profile.py
import uuid
from django.db import models

class EducationalProfileCollege(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    user = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        related_name="educations",
        null=True,
        blank=True
    )
    college_name = models.CharField(max_length=255)

    university = models.ForeignKey(
        "pulse_app.University",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="college_educations"
    )

    custom_university_name = models.CharField(
        max_length=255,
        null=True,
        blank=True
    )

    degree = models.ForeignKey(
        "pulse_app.Degree",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="college_educations"
    )

    custom_degree_name = models.CharField(
        max_length=255,
        null=True,
        blank=True
    )
    marks = models.DecimalField(max_digits=5, decimal_places=2)
    percentage = models.DecimalField(max_digits=5, decimal_places=2)
    passing_year = models.IntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="educations_created"
    )
    updated_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="educations_updated"
    )
    class Meta:
        db_table = "educational_profiles_college"

class EducationProfileSchool(models.Model):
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
        related_name="education_profiles_school",
        null=True,
        blank=True
    )
    
    # School/Education Details
    school_name = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        help_text="School/Institution name"
    )
    
    passing_date = models.DateField(
        null=True,
        blank=True,
        help_text="Date of passing/completion"
    )
    
    marks = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Marks obtained"
    )
    
    percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Percentage scored"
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
        related_name="education_profile_created"
    )
    
    updated_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='updated_by_id',
        related_name="education_profile_updated"
    )
    
    class Meta:
        db_table = "education_profiles_school"
    
    def __str__(self):
        return f"{self.user} - {self.school_name}"
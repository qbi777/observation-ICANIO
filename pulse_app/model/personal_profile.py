# pulse_app/model/personal_profile.py
import uuid
from django.db import models

class PersonalProfile(models.Model):
    class Gender(models.TextChoices):
        MALE = "MALE", "Male"
        FEMALE = "FEMALE", "Female"
        OTHER = "OTHER", "Other"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    user = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="personal_profile"
    )

    gender = models.CharField(max_length=10, choices=Gender.choices)
    date_of_birth = models.DateField(null=True, blank=True)
    phone_number = models.CharField(max_length=20, null=True, blank=True)
    father_name = models.CharField(max_length=100, null=True, blank=True)
    mother_name = models.CharField(max_length=100, null=True, blank=True)
    communication_address = models.TextField(null=True, blank=True)
    permanent_address = models.TextField(null=True, blank=True)
    linkedin_url = models.URLField(null=True, blank=True)
    employee_id = models.CharField(max_length=100, unique=True)
    department = models.ForeignKey(
        "pulse_app.Department",
        on_delete=models.SET_NULL,
        db_column='department_id',
        related_name="personal_profiles",
        null=True,
        blank=True
    )

    designation = models.ForeignKey(
        "pulse_app.Designation",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="personal_profiles"
    )
    hire_date = models.DateField()
    is_active = models.BooleanField(default=True, db_index=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    created_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="profile_created"
    )
    updated_by = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="profile_updated"
    )

    class Meta:
        db_table = "personal_profiles"

    def __str__(self):
        return f"{self.first_name} {self.last_name}"

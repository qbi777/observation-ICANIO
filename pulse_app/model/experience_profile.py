# pulse_app/model/experience_profile.py
import uuid
from django.db import models

class ExperienceProfile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    user = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL,
        related_name="experiences",
        null=True,
        blank=True
    )

    company_name = models.CharField(max_length=255)
    designation = models.CharField(max_length=100)
    years_exp = models.IntegerField()

    class Meta:
        db_table = "experience_profiles"

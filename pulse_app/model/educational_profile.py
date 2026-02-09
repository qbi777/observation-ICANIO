# pulse_app/model/educational_profile.py
import uuid
from django.db import models

class EducationalProfile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    user = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.CASCADE,
        related_name="educations"
    )

    degree_name = models.CharField(max_length=100)
    institution = models.CharField(max_length=255)
    percentage = models.DecimalField(max_digits=5, decimal_places=2)
    passing_year = models.IntegerField()
    document_url = models.URLField(null=True, blank=True)

    class Meta:
        db_table = "educational_profiles"

# pulse_app/model/skill_profile.py
import uuid
from django.db import models

class SkillProfile(models.Model):
    class SkillLevel(models.TextChoices):
        BEGINNER = "BEGINNER", "Beginner"
        INTERMEDIATE = "INTERMEDIATE", "Intermediate"
        EXPERT = "EXPERT", "Expert"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    user = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.CASCADE,
        related_name="skills"
    )

    name = models.CharField(max_length=100)
    level = models.CharField(max_length=15, choices=SkillLevel.choices)
    certification = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        db_table = "skill_profiles"

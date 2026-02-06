import uuid
from django.db import models

class UserProfile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    user = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.CASCADE,
        related_name="profiles"
    )

    designation = models.ForeignKey(
        "pulse_app.Designation",
        on_delete=models.PROTECT,
        related_name="users"
    )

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
        db_table = "user_profiles"

    def __str__(self):
        return f"{self.user} - {self.designation}"

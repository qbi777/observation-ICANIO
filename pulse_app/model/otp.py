# pulse_app/model/otp.py
import uuid
from django.db import models
from django.utils import timezone


class OTPVerification(models.Model):

    class Purpose(models.TextChoices):
        FORGOT_PASSWORD = "FORGOT_PASSWORD"

    id         = models.UUIDField(
                    primary_key=True,
                    default=uuid.uuid4,
                    editable=False
                 )
    user       = models.ForeignKey(
                    "pulse_app.User",
                    on_delete=models.CASCADE,
                    related_name="otp_verifications",
                 )
    purpose    = models.CharField(
                    max_length=30,
                    choices=Purpose.choices,
                    default=Purpose.FORGOT_PASSWORD,
                 )
    otp        = models.CharField(
                    max_length=6,
                    help_text="6-digit OTP"
                 )
    expires_at = models.DateTimeField(
                    help_text="OTP expiry time"
                 )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "otp_verifications"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.email} | {self.purpose}"

    def is_expired(self):
        return timezone.now() > self.expires_at


class OTPVerifiedToken(models.Model):
    """
    Created after OTP is verified in step 2.
    Proves step 2 was completed — allows step 3 reset password.
    Deleted after password reset.
    """

    class Purpose(models.TextChoices):
        FORGOT_PASSWORD = "FORGOT_PASSWORD"

    id         = models.UUIDField(
                    primary_key=True,
                    default=uuid.uuid4,
                    editable=False
                 )
    user       = models.ForeignKey(
                    "pulse_app.User",
                    on_delete=models.CASCADE,
                    related_name="otp_verified_tokens",
                 )
    purpose    = models.CharField(
                    max_length=30,
                    choices=Purpose.choices,
                    default=Purpose.FORGOT_PASSWORD,
                 )
    expires_at = models.DateTimeField(
                    help_text="Token expiry — 5 minutes to complete reset"
                 )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "otp_verified_tokens"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.email} | {self.purpose}"

    def is_expired(self):
        return timezone.now() > self.expires_at
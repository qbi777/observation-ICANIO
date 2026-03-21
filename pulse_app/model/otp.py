# pulse_app/model/otp.py
import uuid
from django.db import models
from django.utils import timezone


class OTPVerification(models.Model):
    """
    Stores the active OTP for a user.
    One record per user at a time — old ones are deleted before creating new.
    Deleted immediately after successful verification.
    """

    class Purpose(models.TextChoices):
        FORGOT_PASSWORD = "FORGOT_PASSWORD"

    id      = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user    = models.ForeignKey(
                  "pulse_app.User",
                  on_delete=models.CASCADE,
                  related_name="otp_verifications",
              )
    purpose = models.CharField(
                  max_length=30,
                  choices=Purpose.choices,
                  default=Purpose.FORGOT_PASSWORD,
              )
    otp           = models.CharField(max_length=6)
    expires_at    = models.DateTimeField(help_text="OTP expires at this time (now + 5 min)")
    resend_enabled_at = models.DateTimeField(
                            null=True, blank=True,
                            help_text="Resend allowed after this time (now + 1 min)"
                        )
    created_at    = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "otp_verifications"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.email} | {self.purpose}"

    def is_expired(self):
        return timezone.now() > self.expires_at

    def is_resend_allowed(self):
        """True when 1-minute cooldown has passed."""
        if not self.resend_enabled_at:
            return True
        return timezone.now() >= self.resend_enabled_at

    def resend_wait_seconds(self):
        """Seconds remaining before resend is allowed."""
        if self.is_resend_allowed():
            return 0
        return max(0, int((self.resend_enabled_at - timezone.now()).total_seconds()))
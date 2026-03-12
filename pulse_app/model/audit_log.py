# pulse_app/model/audit_log.py
import uuid
from django.db import models


class AuditLog(models.Model):

    class Status(models.TextChoices):
        SUCCESS = "SUCCESS"
        FAILED  = "FAILED"

    class Step(models.TextChoices):
        REQUEST_OTP    = "REQUEST_OTP"
        VERIFY_OTP     = "VERIFY_OTP"
        RESET_PASSWORD = "RESET_PASSWORD"

    class Module(models.TextChoices):
        AUTH    = "AUTH"
        USER    = "USER"
        PROJECT = "PROJECT"
        CLIENT  = "CLIENT"
        ORG     = "ORG"

    id         = models.UUIDField(
                    primary_key=True,
                    default=uuid.uuid4,
                    editable=False
                 )
    module     = models.CharField(
                    max_length=20,
                    choices=Module.choices,
                    help_text="Module where the action occurred"
                 )
    user       = models.ForeignKey(
                    "pulse_app.User",
                    on_delete=models.SET_NULL,
                    null=True,
                    blank=True,
                    related_name="audit_logs",
                    help_text="Null if user not found"
                 )
    step       = models.CharField(
                    max_length=20,
                    choices=Step.choices,
                    help_text="Step where action occurred"
                 )
    status     = models.CharField(
                    max_length=10,
                    choices=Status.choices,
                    help_text="SUCCESS or FAILED"
                 )
    ip_address = models.GenericIPAddressField(
                    null=True,
                    blank=True,
                    help_text="IP address of the request"
                 )
    user_agent = models.TextField(
                    null=True,
                    blank=True,
                    help_text="Browser or device info"
                 )
    timestamp  = models.DateTimeField(
                    auto_now_add=True,
                    help_text="When the action occurred"
                 )

    class Meta:
        db_table = "audit_logs"
        ordering = ["-timestamp"]

    def __str__(self):
        return f"{self.module} | {self.step} | {self.status} | {self.timestamp}"
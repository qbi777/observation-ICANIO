"""
pulse_app/model/resource_allocation_request_email_log.py

One row per email attempt for a resource allocation request.
Written by the Celery task after every send attempt — success or failure.
Used for audit and debugging of failed notifications.
"""
import uuid
from django.db import models
from django.conf import settings


class ResourceAllocationRequestEmailLog(models.Model):

    TYPE_REQUEST_SENT   = "request_sent"
    TYPE_APPROVED       = "approved"
    TYPE_REJECTED       = "rejected"
    TYPE_ALLOCATED      = "allocated"
    TYPE_DM1_ALLOCATED  = "dm1_allocated"   # DM-01 allocates own employee

    NOTIFICATION_TYPE_CHOICES = [
        (TYPE_REQUEST_SENT,  "Request Sent"),
        (TYPE_APPROVED,      "Approved"),
        (TYPE_REJECTED,      "Rejected"),
        (TYPE_ALLOCATED,     "Allocated"),
        (TYPE_DM1_ALLOCATED, "DM1 Allocated Own Employee"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    request = models.ForeignKey(
        "pulse_app.ResourceAllocationRequest",
        on_delete=models.CASCADE,
        related_name="email_logs",
    )

    notification_type = models.CharField(
        max_length=30,
        choices=NOTIFICATION_TYPE_CHOICES,
    )

    sent_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="rr_email_logs",
    )

    sent_at  = models.DateTimeField()
    is_sent  = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "resource_allocation_request_email_logs"
        ordering = ["-sent_at"]

    def __str__(self):
        return (
            f"{self.notification_type} → "
            f"{self.sent_to_id} | sent={self.is_sent}"
        )
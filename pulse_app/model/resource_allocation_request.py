"""
pulse_app/model/resource_allocation_request.py

Stores a formal resource request from one Delivery Manager to another.
One row = one request lifecycle (pending → approved / rejected).
"""
import uuid
from django.db import models
from django.conf import settings


class ResourceAllocationRequest(models.Model):

    STATUS_PENDING  = "pending"
    STATUS_APPROVED = "approved"
    STATUS_REJECTED = "rejected"

    STATUS_CHOICES = [
        (STATUS_PENDING,  "Pending"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_REJECTED, "Rejected"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    org_id = models.UUIDField()

    project = models.ForeignKey(
        "pulse_app.Project",
        on_delete=models.CASCADE,
        related_name="resource_requests",
    )

    # The DM who raises the request
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="resource_requests_sent",
    )

    # The DM who receives the request (owns the employee)
    requested_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="resource_requests_received",
    )

    # The specific employee being requested
    employee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="resource_requests_for",
    )

    # Optional: skill/role context for the request
    designation = models.ForeignKey("pulse_app.Designation", on_delete=models.CASCADE)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
    )

    # Free-text from requesting DM (context, duration, billing notes, etc.)
    message = models.TextField(null=True, blank=True)

    # Filled by receiving DM when rejecting
    rejection_reason = models.TextField(null=True, blank=True)

    # ── Audit ─────────────────────────────────────────────────────────────────
    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="rr_created",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="rr_updated",
    )

    class Meta:
        db_table = "resource_allocation_requests"
        ordering = ["-created_at"]

    def __str__(self):
        return (
            f"Request by {self.requested_by_id} → "
            f"{self.requested_to_id} for {self.employee_id} "
            f"[{self.status}]"
        )
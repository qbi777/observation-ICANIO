# pulse_app/model/document.py
"""
Stores metadata for every file uploaded to S3.
Actual file lives in S3; this table tracks who uploaded what, where, and when.

Folder layout in S3:
  educational-certificates/{org_id}/{user_id}/{filename}
  project-documents/{org_id}/{project_id}/{filename}
  client-documents/{org_id}/{client_id}/{filename}
"""

import uuid
from django.db import models
from django.conf import settings


class Document(models.Model):

    CATEGORY_EDUCATIONAL = "educational_certificate"
    CATEGORY_PROJECT     = "project_document"
    CATEGORY_CLIENT      = "client_document"

    CATEGORY_CHOICES = [
        (CATEGORY_EDUCATIONAL, "Educational Certificate"),
        (CATEGORY_PROJECT,     "Project Document"),
        (CATEGORY_CLIENT,      "Client Document"),
    ]

    id          = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    org_id      = models.UUIDField(db_index=True)
    category    = models.CharField(max_length=50, choices=CATEGORY_CHOICES, db_index=True)

    # ── Context FKs (only one is filled per category) ─────────────────────────
    user        = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL, null=True, blank=True,
        related_name="educational_documents",
        help_text="Filled for educational_certificate"
    )
    project     = models.ForeignKey(
        "pulse_app.Project",
        on_delete=models.SET_NULL, null=True, blank=True,
        related_name="project_documents",
        help_text="Filled for project_document"
    )
    client      = models.ForeignKey(
        "pulse_app.Client",
        on_delete=models.SET_NULL, null=True, blank=True,
        related_name="client_documents",
        help_text="Filled for client_document"
    )

    # ── File metadata ──────────────────────────────────────────────────────────
    file_name   = models.CharField(max_length=500, help_text="Original filename")
    s3_key      = models.TextField(unique=True, help_text="Full S3 object key")
    s3_url      = models.TextField(help_text="Pre-signed or public URL (refreshed on GET)")
    file_size   = models.PositiveBigIntegerField(null=True, blank=True, help_text="Bytes")
    content_type= models.CharField(max_length=200, null=True, blank=True)

    # ── Soft delete ────────────────────────────────────────────────────────────
    is_deleted  = models.BooleanField(default=False)

    # ── Audit ──────────────────────────────────────────────────────────────────
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL, null=True, blank=True,
        related_name="uploaded_documents"
    )
    updated_by  = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL, null=True, blank=True,
        related_name="updated_documents"
    )
    created_at  = models.DateTimeField(auto_now_add=True)
    updated_at  = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "documents"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.category} | {self.file_name}"
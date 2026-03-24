# pulse_app/model/document.py
"""
SOW Document model with version history.

S3 Folder Structure:
  Document/Client/{client_id}/{uuid}_{filename}
  SOW/project/{project_id}/{uuid}_{filename}

Version History:
  - First upload  → version=1, is_latest=True
  - Every update  → old record is_latest=False, new record version+1, is_latest=True
  - Delete latest → previous version promoted to is_latest=True
  - Full history  → never physically deleted from DB
"""

import uuid
from django.db import models
from django.conf import settings


class Document(models.Model):

    CATEGORY_PROJECT = "project_document"
    CATEGORY_CLIENT  = "client_document"

    CATEGORY_CHOICES = [
        (CATEGORY_PROJECT, "Project SOW Document"),
        (CATEGORY_CLIENT,  "Client SOW Document"),
    ]

    id       = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    org_id   = models.UUIDField(db_index=True)
    category = models.CharField(max_length=50, choices=CATEGORY_CHOICES, db_index=True)

    # ── Context FKs (only one filled per category) ────────────────────────────
    project = models.ForeignKey(
        "pulse_app.Project",
        on_delete=models.SET_NULL, null=True, blank=True,
        related_name="project_documents",
        help_text="Filled for project_document",
    )
    client  = models.ForeignKey(
        "pulse_app.Client",
        on_delete=models.SET_NULL, null=True, blank=True,
        related_name="client_documents",
        help_text="Filled for client_document",
    )

    # ── File metadata ──────────────────────────────────────────────────────────
    file_name    = models.CharField(max_length=500, help_text="Original filename")
    s3_key       = models.TextField(unique=True,    help_text="Full S3 object key")
    s3_url       = models.TextField(                help_text="Pre-signed URL (refreshed on GET)")
    file_size    = models.PositiveBigIntegerField(null=True, blank=True)
    content_type = models.CharField(max_length=200, null=True, blank=True)

    # ── Version history ───────────────────────────────────────────────────────
    version     = models.PositiveIntegerField(
        default=1,
        help_text="Version number — increments on every update",
    )
    is_latest   = models.BooleanField(
        default=True, db_index=True,
        help_text="True only for the latest version",
    )
    change_note = models.TextField(
        null=True, blank=True,
        help_text="What changed in this version",
    )

    # ── Soft delete ────────────────────────────────────────────────────────────
    is_deleted  = models.BooleanField(default=False)

    # ── Audit ──────────────────────────────────────────────────────────────────
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL, null=True, blank=True,
        related_name="uploaded_documents",
    )
    updated_by  = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL, null=True, blank=True,
        related_name="updated_documents",
    )
    created_at  = models.DateTimeField(auto_now_add=True)
    updated_at  = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "documents"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.category} | {self.file_name} | v{self.version}"
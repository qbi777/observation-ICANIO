# pulse_app/model/document.py
"""
Document model with version history support.

S3 Folder Structure:
  users/Education/{user_id}/Schooling/{uuid}_{filename}
  users/Education/{user_id}/University/{uuid}_{filename}
  Document/Client/{client_id}/{uuid}_{filename}
  SOW/project/{project_id}/{uuid}_{filename}

Version History:
  Every upload creates version 1.
  Every update creates a NEW Document record with version incremented.
  Old versions are kept with is_latest=False for full audit trail.
  Only the latest version has is_latest=True.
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
        (CATEGORY_PROJECT,     "Project SOW Document"),
        (CATEGORY_CLIENT,      "Client SOW Document"),
    ]

    id       = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    org_id   = models.UUIDField(db_index=True)
    category = models.CharField(max_length=50, choices=CATEGORY_CHOICES, db_index=True)

    # ── Context FKs (only one filled per category) ────────────────────────────
    user    = models.ForeignKey(
        "pulse_app.User",
        on_delete=models.SET_NULL, null=True, blank=True,
        related_name="educational_documents",
        help_text="Filled for educational_certificate"
    )
    project = models.ForeignKey(
        "pulse_app.Project",
        on_delete=models.SET_NULL, null=True, blank=True,
        related_name="project_documents",
        help_text="Filled for project_document"
    )
    client  = models.ForeignKey(
        "pulse_app.Client",
        on_delete=models.SET_NULL, null=True, blank=True,
        related_name="client_documents",
        help_text="Filled for client_document"
    )

    # ── File metadata ──────────────────────────────────────────────────────────
    file_name    = models.CharField(max_length=500, help_text="Original filename")
    s3_key       = models.TextField(unique=True, help_text="Full S3 object key")
    s3_url       = models.TextField(help_text="Pre-signed URL (refreshed on GET)")
    file_size    = models.PositiveBigIntegerField(null=True, blank=True)
    content_type = models.CharField(max_length=200, null=True, blank=True)

    # ── Sub folder (educational only) ─────────────────────────────────────────
    sub_folder   = models.CharField(
        max_length=50, null=True, blank=True,
        help_text="Schooling or University"
    )

    # ── Version history ───────────────────────────────────────────────────────
    version     = models.PositiveIntegerField(
        default=1,
        help_text="Version number — increments on every update"
    )
    is_latest   = models.BooleanField(
        default=True, db_index=True,
        help_text="True only for the latest version"
    )
    change_note = models.TextField(
        null=True, blank=True,
        help_text="What changed in this version (optional)"
    )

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
        return f"{self.category} | {self.file_name} | v{self.version}"
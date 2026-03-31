# pulse_app/service/s3_service.py
"""
S3 operations for SOW documents.

KEY CONCEPTS:
─────────────────────────────────────────────────────────────
UPLOAD vs UPDATE — they are different operations:

  upload_document()  → creates a BRAND NEW independent document
                       version starts at 1, is_latest=True always
                       uploading 3 files = 3 independent documents
                       each document has its own version history

  update_document()  → creates a NEW VERSION of an EXISTING document
                       old record's is_latest → False
                       new record's version = old version + 1
                       use this for "Replace Document" flow only

This fixes the bug where uploading 3 files only showed 1 (the last one)
because upload_document was incorrectly demoting all previous docs to
is_latest=False, treating them as old versions instead of independent docs.

─────────────────────────────────────────────────────────────
S3 FOLDER STRUCTURE:
  SOW/client/<client_id>/<uuid8>_<filename>
  SOW/project/<project_id>/<uuid8>_<filename>

─────────────────────────────────────────────────────────────
DOWNLOAD SECURITY:
  get_download_url() still exists for internal use.
  The controller uses boto3 directly to stream file bytes through Django
  so no pre-signed URL is ever sent to the frontend.
─────────────────────────────────────────────────────────────
"""

import logging
import uuid

import boto3
from botocore.exceptions import ClientError
from django.conf import settings
from django.db import transaction

from pulse_app.model.document import Document
from pulse_app.utils.exception_handler import AppException
from pulse_app.constants.document_codes import DocumentCodes

logger = logging.getLogger(__name__)


# ── Private helpers ───────────────────────────────────────────────────────────

def _raise_if(condition: bool, code: str):
    if condition:
        raise AppException(code)


def _get_document_or_raise(document_id) -> Document:
    doc = Document.objects.filter(id=document_id, is_deleted=False).first()
    _raise_if(not doc, DocumentCodes.NotFound.DOCUMENT_NOT_FOUND)
    return doc


def _get_s3_client():
    return boto3.client(
        "s3",
        region_name=settings.AWS_S3_REGION_NAME,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
    )


def _upload_to_s3(s3_key: str, file_obj, content_type: str):
    try:
        _get_s3_client().upload_fileobj(
            file_obj,
            settings.AWS_STORAGE_BUCKET_NAME,
            s3_key,
            ExtraArgs={"ContentType": content_type},
        )
        logger.info("S3 upload OK: %s", s3_key)
    except ClientError as e:
        logger.error("S3 upload FAILED key=%s: %s", s3_key, e)
        raise AppException(DocumentCodes.Error.S3_UPLOAD_FAILED)


def _delete_from_s3(s3_key: str):
    try:
        _get_s3_client().delete_object(
            Bucket=settings.AWS_STORAGE_BUCKET_NAME,
            Key=s3_key,
        )
        logger.info("S3 delete OK: %s", s3_key)
    except ClientError as e:
        logger.error("S3 delete FAILED key=%s: %s", s3_key, e)
        raise AppException(DocumentCodes.Error.S3_DELETE_FAILED)


def _build_s3_key(folder_prefix: str, filename: str) -> str:
    """
    Build S3 key using the provided folder prefix.
    folder_prefix should be:
      SOW/client/<client_id>   or   SOW/project/<project_id>

    Result: SOW/client/<client_id>/<uuid8>_<filename>
    """
    unique_id = uuid.uuid4().hex[:8]
    safe_name = filename.replace(" ", "_")
    return f"{folder_prefix.rstrip('/')}/{unique_id}_{safe_name}"


def generate_presigned_url(s3_key: str, expiry: int = 3600) -> str:
    """Generate a pre-signed GET URL (used for View/eye icon only, not Download)."""
    try:
        return _get_s3_client().generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.AWS_STORAGE_BUCKET_NAME, "Key": s3_key},
            ExpiresIn=expiry,
        )
    except ClientError as e:
        logger.error("Pre-signed URL failed key=%s: %s", s3_key, e)
        raise AppException(DocumentCodes.Error.S3_URL_GENERATION_FAILED)


def _serialize_doc(doc: Document, url: str) -> dict:
    return {
        "id":           str(doc.id),
        "doc_type":     doc.doc_type,
        "file_name":    doc.file_name,
        "url":          url,
        "s3_key":       doc.s3_key,
        "file_size":    doc.file_size,
        "content_type": doc.content_type,
        "category":     doc.category,
        "version":      doc.version,
        "is_latest":    doc.is_latest,
        "change_note":  doc.change_note,
        "uploaded_by":  str(doc.uploaded_by_id) if doc.uploaded_by_id else None,
        "created_at":   doc.created_at.isoformat(),
        "updated_at":   doc.updated_at.isoformat(),
    }


def _refresh_and_serialize(doc: Document) -> dict:
    """Refresh pre-signed URL for View (eye icon), save, serialize."""
    fresh_url  = generate_presigned_url(doc.s3_key)
    doc.s3_url = fresh_url
    doc.save(update_fields=["s3_url"])
    return _serialize_doc(doc, fresh_url)


def _build_version_filter(doc: Document) -> dict:
    """
    Build filter dict scoped to the specific document's version group.
    A version group = same file uploaded then replaced (same client/project + same original filename pattern).
    We scope by: category + org_id + context FK + is_deleted=False.
    """
    base = {
        "category":   doc.category,
        "org_id":     doc.org_id,
        "is_deleted": False,
    }
    if doc.project_id:
        return {**base, "project_id": doc.project_id, "id": doc.id}
    else:
        return {**base, "client_id": doc.client_id, "id": doc.id}


# ══════════════════════════════════════════════════════════════════════════════
# Main Service
# ══════════════════════════════════════════════════════════════════════════════

class S3DocumentService:

    # ── Upload (NEW independent document) ────────────────────────────────────
    #
    # IMPORTANT: upload_document creates a BRAND NEW independent document.
    # It does NOT touch or demote any existing documents.
    #
    # Uploading 3 files → 3 independent documents, each with version=1
    # Each shows up separately in the list with is_latest=True
    #
    # Version history only applies inside update_document() when
    # the user explicitly replaces one specific document.
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    def upload_document(
        file_obj,
        filename: str,
        content_type: str,
        category: str,
        org_id,
        context_id,
        uploaded_by,
        project=None,
        client=None,
        change_note=None,
        doc_type: str = None,
        folder_prefix: str = None,
    ) -> Document:
        """
        Upload a brand new independent SOW document.

        Every call to this method creates a SEPARATE document with version=1.
        Uploading 3 files = 3 rows in DB, all with is_latest=True.
        They are NOT versions of each other — they are independent documents.

        Version history (old → new) is only created by update_document().
        """
        # Build S3 key using folder_prefix or fall back to category-based path
        if folder_prefix:
            s3_key = _build_s3_key(folder_prefix, filename)
        elif category == Document.CATEGORY_CLIENT:
            s3_key = _build_s3_key(f"SOW/client/{context_id}", filename)
        else:
            s3_key = _build_s3_key(f"SOW/project/{context_id}", filename)

        # Upload to S3
        _upload_to_s3(s3_key, file_obj, content_type)

        # Create DB record — version=1, is_latest=True, INDEPENDENT
        # We do NOT touch any existing documents
        doc = Document.objects.create(
            org_id=org_id,
            category=category,
            doc_type=doc_type or Document.DOC_TYPE_SOW,
            project=project,
            client=client,
            file_name=filename,
            s3_key=s3_key,
            s3_url=generate_presigned_url(s3_key),
            file_size=getattr(file_obj, "size", None),
            content_type=content_type,
            version=1,          # always 1 for a brand new upload
            is_latest=True,     # always True for a brand new upload
            change_note=change_note,
            uploaded_by=uploaded_by,
            updated_by=uploaded_by,
        )

        logger.info(
            "upload_document: created doc id=%s file=%s version=1 client=%s project=%s",
            doc.id, filename, client.id if client else None,
            project.id if project else None,
        )
        return doc

    # ── Update (NEW VERSION of an existing document) ──────────────────────────
    #
    # This is the "Replace Document" flow.
    # Old doc: is_latest → False (kept for audit)
    # New doc: version = old.version + 1, is_latest = True
    #
    # Called when user clicks "Replace Document" on the edit page.
    # They pass the old doc_id + new file.
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    def update_document(
        document_id,
        file_obj,
        filename: str,
        content_type: str,
        updated_by,
        change_note: str = None,
    ) -> Document:
        """
        Create a new version of a specific existing document.
        Old record: is_latest=False (preserved for audit trail).
        New record: version = old.version + 1, is_latest=True.
        """
        old_doc = _get_document_or_raise(document_id)

        # Build S3 key in same folder as old doc
        folder = "/".join(old_doc.s3_key.split("/")[:-1])  # strip filename
        new_key = _build_s3_key(folder, filename)

        _upload_to_s3(new_key, file_obj, content_type)

        with transaction.atomic():
            # Demote old version only
            old_doc.is_latest = False
            old_doc.save(update_fields=["is_latest"])

            new_doc = Document.objects.create(
                org_id=old_doc.org_id,
                category=old_doc.category,
                doc_type=old_doc.doc_type,
                project=old_doc.project,
                client=old_doc.client,
                file_name=filename,
                s3_key=new_key,
                s3_url=generate_presigned_url(new_key),
                file_size=getattr(file_obj, "size", None),
                content_type=content_type,
                version=old_doc.version + 1,
                is_latest=True,
                change_note=change_note,
                uploaded_by=old_doc.uploaded_by,
                updated_by=updated_by,
            )

        logger.info(
            "update_document: old id=%s v%s → new id=%s v%s",
            old_doc.id, old_doc.version, new_doc.id, new_doc.version,
        )
        return new_doc

    # ── Delete ────────────────────────────────────────────────────────────────

    @staticmethod
    def delete_document(document_id, deleted_by) -> str:
        """
        Soft-delete DB record + hard-delete from S3.
        If this was is_latest, promote the previous version of the SAME doc group.
        """
        doc = _get_document_or_raise(document_id)
        _delete_from_s3(doc.s3_key)

        with transaction.atomic():
            was_latest     = doc.is_latest
            doc.is_deleted = True
            doc.is_latest  = False
            doc.updated_by = deleted_by
            doc.save(update_fields=["is_deleted", "is_latest", "updated_by", "updated_at"])

            # If this was the latest version of its group, promote previous version.
            # A "group" = same client/project + same original doc (matched by s3_key prefix).
            # We look for other non-deleted records with the same client/project
            # that are NOT this doc, and pick the most recent is_latest=False one.
            if was_latest:
                context_filter = {
                    "category":   doc.category,
                    "org_id":     doc.org_id,
                    "is_deleted": False,
                    "is_latest":  False,
                }
                if doc.project_id:
                    context_filter["project_id"] = doc.project_id
                else:
                    context_filter["client_id"] = doc.client_id

                # Only promote if there's a previous version (same file group)
                # We identify the group by looking for docs with matching prefix
                # in s3_key (same folder + similar filename)
                key_prefix = "/".join(doc.s3_key.split("/")[:-1])  # folder path
                prev = (
                    Document.objects
                    .filter(**context_filter, s3_key__startswith=key_prefix + "/")
                    .order_by("-version")
                    .first()
                )
                if prev:
                    prev.is_latest = True
                    prev.save(update_fields=["is_latest"])
                    logger.info(
                        "delete_document: promoted v%s id=%s as latest",
                        prev.version, prev.id,
                    )

        logger.info("delete_document: soft-deleted id=%s", document_id)
        return str(doc.id)

    # ── List (latest docs — one per independent upload) ───────────────────────

    @staticmethod
    def list_documents(category: str, org_id, context_id_field: str, context_id) -> list:
        """
        List all LATEST documents for a client or project.
        Each independent upload appears as a separate row.
        Results ordered by created_at descending (newest first).
        """
        docs = Document.objects.filter(
            category=category,
            org_id=org_id,
            is_deleted=False,
            is_latest=True,
            **{context_id_field: context_id},
        ).order_by("-created_at")

        return [_refresh_and_serialize(doc) for doc in docs]

    # ── Version history ───────────────────────────────────────────────────────

    @staticmethod
    def list_versions(category: str, org_id, context_id_field: str, context_id) -> list:
        """All versions (including replaced ones) for audit trail."""
        docs = Document.objects.filter(
            category=category,
            org_id=org_id,
            is_deleted=False,
            **{context_id_field: context_id},
        ).order_by("-created_at", "-version")

        return [_refresh_and_serialize(doc) for doc in docs]

    # ── Download URL (internal use — for View/eye icon only) ─────────────────

    @staticmethod
    def get_download_url(document_id) -> dict:
        """
        Generate a fresh pre-signed URL.
        Used internally for the View (eye icon) feature only.
        NOT used for the Download button — that streams through Django.
        """
        doc       = _get_document_or_raise(document_id)
        fresh_url = generate_presigned_url(doc.s3_key)
        doc.s3_url = fresh_url
        doc.save(update_fields=["s3_url"])

        return {
            "id":         str(doc.id),
            "doc_type":   doc.doc_type,
            "file_name":  doc.file_name,
            "url":        fresh_url,
            "version":    doc.version,
            "expires_in": "3600 seconds",
        }
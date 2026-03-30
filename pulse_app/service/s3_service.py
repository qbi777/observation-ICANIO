# pulse_app/service/s3_service.py
"""
S3 operations for SOW documents with full version history.

S3 Folder Structure:
  Document/Client/{client_id}/{uuid}_{filename}
  SOW/project/{project_id}/{uuid}_{filename}

Version History:
  - First upload  → version=1, is_latest=True
  - Every update  → old record is_latest=False, new record version+1, is_latest=True
  - Delete latest → previous version promoted to is_latest=True
  - Full history  → never physically deleted from DB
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


# ── Private Helpers ───────────────────────────────────────────────────────────

def _raise_if(condition: bool, code: str):
    """Raise AppException when condition is True."""
    if condition:
        raise AppException(code)


def _get_document_or_raise(document_id) -> Document:
    """Fetch active document or raise not found."""
    doc = Document.objects.filter(id=document_id, is_deleted=False).first()
    _raise_if(not doc, DocumentCodes.NotFound.DOCUMENT_NOT_FOUND)
    return doc


def _get_s3_client():
    """Create and return a boto3 S3 client."""
    return boto3.client(
        "s3",
        region_name=settings.AWS_S3_REGION_NAME,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
    )


def _upload_to_s3(s3_key: str, file_obj, content_type: str):
    """Upload a file object to S3. Raises on failure."""
    try:
        _get_s3_client().upload_fileobj(
            file_obj,
            settings.AWS_STORAGE_BUCKET_NAME,
            s3_key,
            ExtraArgs={"ContentType": content_type},
        )
        logger.info("Uploaded to S3: %s", s3_key)
    except ClientError as e:
        logger.error("S3 upload failed key=%s: %s", s3_key, e)
        raise AppException(DocumentCodes.Error.S3_UPLOAD_FAILED)


def _delete_from_s3(s3_key: str):
    """Hard-delete a file from S3. Raises on failure."""
    try:
        _get_s3_client().delete_object(
            Bucket=settings.AWS_STORAGE_BUCKET_NAME,
            Key=s3_key,
        )
        logger.info("Deleted S3 object: %s", s3_key)
    except ClientError as e:
        logger.error("S3 delete failed key=%s: %s", s3_key, e)
        raise AppException(DocumentCodes.Error.S3_DELETE_FAILED)


def _build_s3_key(category: str, context_id, filename: str) -> str:
    """
    Build S3 object key based on category.

    client_document  → Document/Client/{client_id}/{uuid}_{filename}
    project_document → SOW/project/{project_id}/{uuid}_{filename}
    """
    unique_id = uuid.uuid4().hex[:8]
    safe_name = filename.replace(" ", "_")

    key_map = {
        Document.CATEGORY_CLIENT:  f"Document/Client/{context_id}/{unique_id}_{safe_name}",
        Document.CATEGORY_PROJECT: f"SOW/project/{context_id}/{unique_id}_{safe_name}",
    }

    _raise_if(category not in key_map, DocumentCodes.Validation.INVALID_CATEGORY)

    return key_map[category]


def generate_presigned_url(s3_key: str, expiry: int = 3600) -> str:
    """Generate a pre-signed GET URL valid for expiry seconds (default 1 hour)."""
    try:
        return _get_s3_client().generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.AWS_STORAGE_BUCKET_NAME, "Key": s3_key},
            ExpiresIn=expiry,
        )
    except ClientError as e:
        logger.error("Failed to generate pre-signed URL for key=%s: %s", s3_key, e)
        raise AppException(DocumentCodes.Error.S3_URL_GENERATION_FAILED)


def _context_id_from_doc(doc: Document):
    """Extract the context UUID (client/project) from a Document."""
    return doc.client_id or doc.project_id or uuid.uuid4()


def _build_context_filter(doc: Document) -> dict:
    """Build a filter dict scoped to the document's owner context."""
    base = {
        "category":   doc.category,
        "org_id":     doc.org_id,
        "is_deleted": False,
    }
    context_key   = "project_id" if doc.project_id else "client_id"
    context_value = getattr(doc, context_key)
    return {**base, context_key: context_value}


def _serialize_doc(doc: Document, url: str) -> dict:
    """Serialize a Document instance to a response dict."""
    return {
        "id":           str(doc.id),
        "doc_type":     doc.doc_type,       # "SOW", "NDA", etc.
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
    """Refresh pre-signed URL, save, and serialize."""
    fresh_url  = generate_presigned_url(doc.s3_key)
    doc.s3_url = fresh_url
    doc.save(update_fields=["s3_url"])
    return _serialize_doc(doc, fresh_url)


# ── Main Service ──────────────────────────────────────────────────────────────

class S3DocumentService:

    # ── Upload ────────────────────────────────────────────────────────────────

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
        doc_type: str = None,       # e.g. "SOW", "NDA", "Invoice" — defaults to Document.DOC_TYPE_SOW
    ) -> Document:
        """
        Upload a new document.
        Auto-increments version if a latest version already exists.
        doc_type defaults to "SOW" if not provided.
        """
        s3_key = _build_s3_key(category, context_id, filename)
        _upload_to_s3(s3_key, file_obj, content_type)

        with transaction.atomic():
            context_filter = {
                "category":   category,
                "org_id":     org_id,
                "is_deleted": False,
                **({"project": project} if project else {"client": client}),
            }

            latest      = Document.objects.filter(**context_filter, is_latest=True).first()
            new_version = (latest.version + 1) if latest else 1

            Document.objects.filter(**context_filter, is_latest=True).update(is_latest=False)

            doc = Document.objects.create(
                org_id=org_id,
                category=category,
                doc_type=doc_type or Document.DOC_TYPE_SOW,   # always SOW unless explicitly passed
                project=project,
                client=client,
                file_name=filename,
                s3_key=s3_key,
                s3_url=generate_presigned_url(s3_key),
                file_size=getattr(file_obj, "size", None),
                content_type=content_type,
                version=new_version,
                is_latest=True,
                change_note=change_note,
                uploaded_by=uploaded_by,
                updated_by=uploaded_by,
            )

        logger.info("Document created id=%s version=%s key=%s", doc.id, doc.version, s3_key)
        return doc

    # ── Update (New Version) ──────────────────────────────────────────────────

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
        Upload a new version of an existing SOW document.
        Old version kept in DB with is_latest=False for full audit trail.
        """
        old_doc    = _get_document_or_raise(document_id)
        context_id = _context_id_from_doc(old_doc)
        new_key    = _build_s3_key(old_doc.category, context_id, filename)

        _upload_to_s3(new_key, file_obj, content_type)

        with transaction.atomic():
            Document.objects.filter(
                **_build_context_filter(old_doc),
                is_latest=True,
            ).update(is_latest=False)

            new_doc = Document.objects.create(
                org_id=old_doc.org_id,
                category=old_doc.category,
                doc_type=old_doc.doc_type,             # inherit doc_type from old version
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

        logger.info("Document updated id=%s new_version=%s", new_doc.id, new_doc.version)
        return new_doc

    # ── Delete ────────────────────────────────────────────────────────────────

    @staticmethod
    def delete_document(document_id, deleted_by) -> str:
        """
        Soft-delete the DB record and hard-delete from S3.
        Promotes previous version to is_latest=True when latest is deleted.
        """
        doc = _get_document_or_raise(document_id)
        _delete_from_s3(doc.s3_key)

        with transaction.atomic():
            was_latest     = doc.is_latest
            doc.is_deleted = True
            doc.is_latest  = False
            doc.updated_by = deleted_by
            doc.save(update_fields=["is_deleted", "is_latest", "updated_by", "updated_at"])

            prev = (
                Document.objects
                .filter(**_build_context_filter(doc))
                .order_by("-version")
                .first()
            )

            was_latest and prev and prev.__setattr__("is_latest", True) or None
            was_latest and prev and prev.save(update_fields=["is_latest"])
            was_latest and logger.info("Promoted version %s as latest", getattr(prev, "version", "none"))

        logger.info("Document soft-deleted id=%s", document_id)
        return str(doc.id)

    # ── List (latest only) ────────────────────────────────────────────────────

    @staticmethod
    def list_documents(category: str, org_id, context_id_field: str, context_id) -> list:
        """List only the latest version of SOW documents for a given context."""
        docs = Document.objects.filter(
            category=category,
            org_id=org_id,
            is_deleted=False,
            is_latest=True,
            **{context_id_field: context_id},
        ).order_by("-created_at")

        return [_refresh_and_serialize(doc) for doc in docs]

    # ── Version History ───────────────────────────────────────────────────────

    @staticmethod
    def list_versions(category: str, org_id, context_id_field: str, context_id) -> list:
        """List ALL versions of SOW documents for a context (full audit trail)."""
        docs = Document.objects.filter(
            category=category,
            org_id=org_id,
            is_deleted=False,
            **{context_id_field: context_id},
        ).order_by("-version")

        return [_refresh_and_serialize(doc) for doc in docs]

    # ── Download ──────────────────────────────────────────────────────────────

    @staticmethod
    def get_download_url(document_id) -> dict:
        """Generate a fresh pre-signed download URL for a SOW document."""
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
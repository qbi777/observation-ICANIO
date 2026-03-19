# pulse_app/service/s3_service.py
"""
All S3 operations live here.
- Upload, replace (update), delete files in S3
- Generate pre-signed URLs for secure download
- Build consistent S3 key paths per category
- Save/update Document metadata in DB

No request/Response objects. No permission checks (done in controller).
"""

import logging
import uuid

import boto3
from botocore.exceptions import ClientError
from django.conf import settings

from pulse_app.model.document import Document
from pulse_app.utils.exception_handler import AppException
from pulse_app.constants.document_codes import DocumentCodes

logger = logging.getLogger(__name__)


# ── S3 client (lazy singleton) ────────────────────────────────────────────────

def _get_s3_client():
    return boto3.client(
        "s3",
        region_name=settings.AWS_S3_REGION_NAME,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
    )


# ── S3 key builders ───────────────────────────────────────────────────────────

def _build_s3_key(category: str, org_id, context_id, filename: str) -> str:
    """
    Build the S3 object key based on category.

    educational_certificate → users/education/{user_id}/{uuid}_{filename}
    client_document         → clients/sow/{client_id}/{uuid}_{filename}
    project_document        → projects/sow/{project_id}/{uuid}_{filename}
    """
    unique_id = uuid.uuid4().hex[:8]
    safe_name = filename.replace(" ", "_")

    folder_map = {
        Document.CATEGORY_EDUCATIONAL: f"users/education/{context_id}/{unique_id}_{safe_name}",
        Document.CATEGORY_CLIENT:      f"clients/sow/{context_id}/{unique_id}_{safe_name}",
        Document.CATEGORY_PROJECT:     f"projects/sow/{context_id}/{unique_id}_{safe_name}",
    }

    if category not in folder_map:
        raise AppException(DocumentCodes.Validation.INVALID_CATEGORY)

    return folder_map[category]


# ── Pre-signed URL ────────────────────────────────────────────────────────────

def generate_presigned_url(s3_key: str, expiry: int = 3600) -> str:
    """Generate a pre-signed URL valid for `expiry` seconds (default 1 hour)."""
    s3 = _get_s3_client()
    try:
        url = s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.AWS_STORAGE_BUCKET_NAME, "Key": s3_key},
            ExpiresIn=expiry,
        )
        return url
    except ClientError as e:
        logger.error("Failed to generate pre-signed URL for key=%s: %s", s3_key, e)
        raise AppException(DocumentCodes.Error.S3_URL_GENERATION_FAILED)


# ── Upload ────────────────────────────────────────────────────────────────────

class S3DocumentService:

    @staticmethod
    def upload_document(
        file_obj,
        filename: str,
        content_type: str,
        category: str,
        org_id,
        context_id,       # user_id / project_id / client_id
        uploaded_by,
        # optional FK objects — only one is set per category
        user=None,
        project=None,
        client=None,
    ) -> Document:
        """
        Upload a file to S3 and save Document metadata.
        Returns the created Document instance.
        """
        s3_key = _build_s3_key(category, org_id, context_id, filename)
        s3     = _get_s3_client()

        try:
            s3.upload_fileobj(
                file_obj,
                settings.AWS_STORAGE_BUCKET_NAME,
                s3_key,
                ExtraArgs={"ContentType": content_type},
            )
            logger.info("Uploaded to S3: %s", s3_key)
        except ClientError as e:
            logger.error("S3 upload failed for key=%s: %s", s3_key, e)
            raise AppException(DocumentCodes.Error.S3_UPLOAD_FAILED)

        file_size = getattr(file_obj, "size", None)

        doc = Document.objects.create(
            org_id=org_id,
            category=category,
            user=user,
            project=project,
            client=client,
            file_name=filename,
            s3_key=s3_key,
            s3_url=generate_presigned_url(s3_key),
            file_size=file_size,
            content_type=content_type,
            uploaded_by=uploaded_by,
            updated_by=uploaded_by,
        )
        logger.info("Document created id=%s key=%s", doc.id, s3_key)
        return doc

    @staticmethod
    def replace_document(
        document_id,
        file_obj,
        filename: str,
        content_type: str,
        updated_by,
    ) -> Document:
        """
        Replace (update) an existing document:
        1. Delete old S3 object
        2. Upload new S3 object
        3. Update Document metadata in DB
        Returns updated Document.
        """
        doc = Document.objects.filter(id=document_id, is_deleted=False).first()
        if not doc:
            raise AppException(DocumentCodes.NotFound.DOCUMENT_NOT_FOUND)

        # Delete old S3 object
        S3DocumentService._delete_s3_object(doc.s3_key)

        # Build new key (same folder structure)
        new_key = _build_s3_key(doc.category, doc.org_id, _context_id_from_doc(doc), filename)
        s3      = _get_s3_client()

        try:
            s3.upload_fileobj(
                file_obj,
                settings.AWS_STORAGE_BUCKET_NAME,
                new_key,
                ExtraArgs={"ContentType": content_type},
            )
            logger.info("Replaced S3 object: old=%s new=%s", doc.s3_key, new_key)
        except ClientError as e:
            logger.error("S3 replace upload failed key=%s: %s", new_key, e)
            raise AppException(DocumentCodes.Error.S3_UPLOAD_FAILED)

        file_size = getattr(file_obj, "size", None)

        doc.file_name    = filename
        doc.s3_key       = new_key
        doc.s3_url       = generate_presigned_url(new_key)
        doc.content_type = content_type
        doc.file_size    = file_size if file_size else doc.file_size
        doc.updated_by   = updated_by
        doc.save(update_fields=[
            "file_name", "s3_key", "s3_url", "content_type",
            "file_size", "updated_by", "updated_at"
        ])
        return doc

    @staticmethod
    def delete_document(document_id, deleted_by) -> str:
        """
        Soft-delete the Document record and hard-delete the S3 object.
        Returns the deleted document id.
        """
        doc = Document.objects.filter(id=document_id, is_deleted=False).first()
        if not doc:
            raise AppException(DocumentCodes.NotFound.DOCUMENT_NOT_FOUND)

        S3DocumentService._delete_s3_object(doc.s3_key)

        doc.is_deleted = True
        doc.updated_by = deleted_by
        doc.save(update_fields=["is_deleted", "updated_by", "updated_at"])
        logger.info("Document soft-deleted id=%s", document_id)
        return str(doc.id)

    @staticmethod
    def list_documents(category: str, org_id, context_id_field: str, context_id) -> list:
        """
        List all active documents for a given category + context.
        Refreshes pre-signed URLs on every list call.
        """
        filter_kwargs = {
            "category":   category,
            "org_id":     org_id,
            "is_deleted": False,
            context_id_field: context_id,
        }
        docs = Document.objects.filter(**filter_kwargs).order_by("-created_at")
        result = []
        for doc in docs:
            fresh_url = generate_presigned_url(doc.s3_key)
            doc.s3_url = fresh_url
            doc.save(update_fields=["s3_url"])
            result.append(_serialize_doc(doc, fresh_url))
        return result

    # ── Internal helpers ──────────────────────────────────────────────────────

    @staticmethod
    def _delete_s3_object(s3_key: str):
        s3 = _get_s3_client()
        try:
            s3.delete_object(Bucket=settings.AWS_STORAGE_BUCKET_NAME, Key=s3_key)
            logger.info("Deleted S3 object: %s", s3_key)
        except ClientError as e:
            logger.error("S3 delete failed for key=%s: %s", s3_key, e)
            raise AppException(DocumentCodes.Error.S3_DELETE_FAILED)


def _context_id_from_doc(doc: Document):
    """Extract the context UUID from a Document for key building."""
    if doc.user_id:
        return doc.user_id
    if doc.project_id:
        return doc.project_id
    if doc.client_id:
        return doc.client_id
    return uuid.uuid4()


def _serialize_doc(doc: Document, url: str) -> dict:
    return {
        "id":           str(doc.id),
        "file_name":    doc.file_name,
        "url":          url,
        "file_size":    doc.file_size,
        "content_type": doc.content_type,
        "uploaded_by":  str(doc.uploaded_by_id) if doc.uploaded_by_id else None,
        "created_at":   doc.created_at.isoformat(),
    }
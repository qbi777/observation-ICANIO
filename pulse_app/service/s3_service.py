# pulse_app/service/s3_service.py
"""
S3 operations for SOW documents.

KEY RULES:
──────────────────────────────────────────────────────────────
upload_document()  → creates a BRAND NEW independent document
                     version=1, is_latest=True
                     does NOT touch any other existing documents
                     3 uploads = 3 independent docs all showing in list

update_document()  → creates a NEW VERSION of ONE specific existing doc
                     old doc: is_latest=False (kept for audit)
                     new doc: version = old+1, is_latest=True
                     used for "Replace Document" flow only

delete_document()  → soft-deletes DB record + hard-deletes from S3
                     does NOT promote any other doc
                     each doc is independent — no version chain to promote

delete_client/project → fetch all docs for that client/project
                         call delete_document() on each one

SECURE DOWNLOAD:
  stream_s3_file() streams bytes through Django.
  S3 URL never sent to frontend.
  JWT token required — no token = 401.
──────────────────────────────────────────────────────────────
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


# ── Private helpers ────────────────────────────────────────────────────────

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


def _build_s3_key(category: str, context_id, filename: str) -> str:
    unique_id = uuid.uuid4().hex[:8]
    safe_name = filename.replace(" ", "_")
    key_map = {
        Document.CATEGORY_CLIENT:  f"Document/Client/{context_id}/{unique_id}_{safe_name}",
        Document.CATEGORY_PROJECT: f"SOW/project/{context_id}/{unique_id}_{safe_name}",
    }
    _raise_if(category not in key_map, DocumentCodes.Validation.INVALID_CATEGORY)
    return key_map[category]


def generate_presigned_url(s3_key: str, expiry: int = 3600) -> str:
    """Internal use only — stored in doc.s3_url. Never sent to frontend for download."""
    try:
        return _get_s3_client().generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.AWS_STORAGE_BUCKET_NAME, "Key": s3_key},
            ExpiresIn=expiry,
        )
    except ClientError as e:
        logger.error("Presigned URL failed key=%s: %s", s3_key, e)
        raise AppException(DocumentCodes.Error.S3_URL_GENERATION_FAILED)


def stream_s3_file(s3_key: str):
    """
    Fetch file bytes from S3 and return StreamingBody.
    Used by download_document view — streams bytes through Django.
    S3 URL is never exposed to the client.
    """
    try:
        response = _get_s3_client().get_object(
            Bucket=settings.AWS_STORAGE_BUCKET_NAME,
            Key=s3_key,
        )
        return response["Body"]
    except ClientError as e:
        logger.error("S3 stream failed key=%s: %s", s3_key, e)
        raise AppException(DocumentCodes.Error.S3_UPLOAD_FAILED)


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
    fresh_url  = generate_presigned_url(doc.s3_key)
    doc.s3_url = fresh_url
    doc.save(update_fields=["s3_url"])
    return _serialize_doc(doc, fresh_url)


# ══════════════════════════════════════════════════════════════════════════════
# Main Service
# ══════════════════════════════════════════════════════════════════════════════

class S3DocumentService:

    # ── Upload — INDEPENDENT new document ────────────────────────────────────
    # Each call creates one brand new document with version=1, is_latest=True.
    # Does NOT touch or demote any other existing documents.
    # Uploading 3 files = 3 independent rows, all visible in list.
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
    ) -> Document:
        s3_key = _build_s3_key(category, context_id, filename)
        _upload_to_s3(s3_key, file_obj, content_type)

        # Create independent document — version=1, is_latest=True always
        # DO NOT touch any other existing documents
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
            version=1,        # always 1 — independent upload
            is_latest=True,   # always True — independent upload
            change_note=change_note,
            uploaded_by=uploaded_by,
            updated_by=uploaded_by,
        )

        logger.info(
            "upload_document: new independent doc id=%s file=%s client=%s project=%s",
            doc.id, filename,
            client.id if client else None,
            project.id if project else None,
        )
        return doc

    # ── Update — NEW VERSION of one specific existing document ────────────────
    # Only used for "Replace Document" flow.
    # Old doc: is_latest=False (kept for audit trail).
    # New doc: version = old.version + 1, is_latest=True.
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
        old_doc = _get_document_or_raise(document_id)

        # Build S3 key in same folder as the old doc
        folder  = "/".join(old_doc.s3_key.split("/")[:-1])
        new_key = f"{folder}/{uuid.uuid4().hex[:8]}_{filename.replace(' ', '_')}"

        _upload_to_s3(new_key, file_obj, content_type)

        with transaction.atomic():
            # Demote only this specific old doc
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

    # ── Delete — soft-delete DB + hard-delete S3 ──────────────────────────────
    # Each doc is independent — no version promotion needed.
    # Just mark is_deleted=True in DB and delete from S3.
    # ─────────────────────────────────────────────────────────────────────────
    @staticmethod
    def delete_document(document_id, deleted_by) -> str:
        doc = _get_document_or_raise(document_id)

        # Hard-delete from S3
        _delete_from_s3(doc.s3_key)

        # Soft-delete in DB — no version promotion needed
        doc.is_deleted = True
        doc.is_latest  = False
        doc.updated_by = deleted_by
        doc.save(update_fields=["is_deleted", "is_latest", "updated_by", "updated_at"])

        logger.info(
            "delete_document: soft-deleted id=%s file=%s from S3 key=%s",
            doc.id, doc.file_name, doc.s3_key,
        )
        return str(doc.id)

    # ── List latest docs ───────────────────────────────────────────────────────
    @staticmethod
    def list_documents(category: str, org_id, context_id_field: str, context_id) -> list:
        docs = Document.objects.filter(
            category=category,
            org_id=org_id,
            is_deleted=False,
            is_latest=True,
            **{context_id_field: context_id},
        ).order_by("-created_at")
        return [_refresh_and_serialize(doc) for doc in docs]

    # ── Version history ────────────────────────────────────────────────────────
    @staticmethod
    def list_versions(category: str, org_id, context_id_field: str, context_id) -> list:
        docs = Document.objects.filter(
            category=category,
            org_id=org_id,
            is_deleted=False,
            **{context_id_field: context_id},
        ).order_by("-created_at", "-version")
        return [_refresh_and_serialize(doc) for doc in docs]

    # ── Get document for streaming download ───────────────────────────────────
    @staticmethod
    def get_document_for_streaming(document_id) -> Document:
        """
        Fetch Document metadata for the download view.
        View calls stream_s3_file(doc.s3_key) to stream bytes through Django.
        S3 URL is never sent to the client.
        """
        return _get_document_or_raise(document_id)
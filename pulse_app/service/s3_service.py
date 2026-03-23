# pulse_app/service/s3_service.py
"""
All S3 operations with full version history support.

S3 Folder Structure:
  users/Education/{user_id}/Schooling/{uuid}_{filename}
  users/Education/{user_id}/University/{uuid}_{filename}
  Document/Client/{client_id}/{uuid}_{filename}
  SOW/project/{project_id}/{uuid}_{filename}

Version History:
  - First upload        → version=1, is_latest=True
  - Every update        → old record is_latest=False, new record version+1, is_latest=True
  - Delete latest       → marks is_latest=False, previous version becomes latest
  - Full history kept   → never physically deleted from DB (only S3 object removed on delete)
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

EDU_SUB_FOLDERS = ("Schooling", "University")


# ── S3 client ─────────────────────────────────────────────────────────────────

def _get_s3_client():
    return boto3.client(
        "s3",
        region_name=settings.AWS_S3_REGION_NAME,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
    )


# ── S3 key builder ────────────────────────────────────────────────────────────

def _build_s3_key(category: str, context_id, filename: str, sub_folder: str = None) -> str:
    """
    users/Education/{user_id}/Schooling/{uuid}_{filename}
    users/Education/{user_id}/University/{uuid}_{filename}
    Document/Client/{client_id}/{uuid}_{filename}
    SOW/project/{project_id}/{uuid}_{filename}
    """
    unique_id = uuid.uuid4().hex[:8]
    safe_name = filename.replace(" ", "_")

    if category == Document.CATEGORY_EDUCATIONAL:
        folder = sub_folder if sub_folder in EDU_SUB_FOLDERS else "Schooling"
        return f"users/Education/{context_id}/{folder}/{unique_id}_{safe_name}"

    elif category == Document.CATEGORY_CLIENT:
        return f"Document/Client/{context_id}/{unique_id}_{safe_name}"

    elif category == Document.CATEGORY_PROJECT:
        return f"SOW/project/{context_id}/{unique_id}_{safe_name}"

    else:
        raise AppException(DocumentCodes.Validation.INVALID_CATEGORY)


# ── Pre-signed URL ────────────────────────────────────────────────────────────

def generate_presigned_url(s3_key: str, expiry: int = 3600) -> str:
    """Generate a pre-signed GET URL valid for expiry seconds (default 1 hour)."""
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


# ── Context ID helper ─────────────────────────────────────────────────────────

def _context_id_from_doc(doc: Document):
    if doc.user_id:
        return doc.user_id
    if doc.client_id:
        return doc.client_id
    if doc.project_id:
        return doc.project_id
    return uuid.uuid4()


# ── Serializer ────────────────────────────────────────────────────────────────

def _serialize_doc(doc: Document, url: str) -> dict:
    return {
        "id":           str(doc.id),
        "file_name":    doc.file_name,
        "url":          url,
        "s3_key":       doc.s3_key,
        "file_size":    doc.file_size,
        "content_type": doc.content_type,
        "category":     doc.category,
        "sub_folder":   doc.sub_folder,
        "version":      doc.version,
        "is_latest":    doc.is_latest,
        "change_note":  doc.change_note,
        "uploaded_by":  str(doc.uploaded_by_id) if doc.uploaded_by_id else None,
        "created_at":   doc.created_at.isoformat(),
        "updated_at":   doc.updated_at.isoformat(),
    }


# ── Main Service ──────────────────────────────────────────────────────────────

class S3DocumentService:

    # ── Upload (Version 1) ────────────────────────────────────────────────────

    @staticmethod
    def upload_document(
        file_obj,
        filename: str,
        content_type: str,
        category: str,
        org_id,
        context_id,
        uploaded_by,
        user=None,
        project=None,
        client=None,
        sub_folder=None,
        change_note=None,
    ) -> Document:
        """
        Upload a new document (version 1).
        For SOW: if a latest version exists, this creates version N+1.
        """
        s3_key = _build_s3_key(category, context_id, filename, sub_folder)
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
            logger.error("S3 upload failed key=%s: %s", s3_key, e)
            raise AppException(DocumentCodes.Error.S3_UPLOAD_FAILED)

        with transaction.atomic():
            # Get current latest version for this context
            filter_kwargs = {"category": category, "org_id": org_id, "is_deleted": False}
            if user:
                filter_kwargs["user"] = user
            elif project:
                filter_kwargs["project"] = project
            elif client:
                filter_kwargs["client"] = client

            latest = Document.objects.filter(**filter_kwargs, is_latest=True).first()
            new_version = (latest.version + 1) if latest else 1

            # Mark previous latest as not latest
            if latest:
                Document.objects.filter(**filter_kwargs, is_latest=True).update(is_latest=False)

            doc = Document.objects.create(
                org_id=org_id,
                category=category,
                user=user,
                project=project,
                client=client,
                file_name=filename,
                s3_key=s3_key,
                s3_url=generate_presigned_url(s3_key),
                file_size=getattr(file_obj, "size", None),
                content_type=content_type,
                sub_folder=sub_folder,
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
        sub_folder: str = None,
        change_note: str = None,
    ) -> Document:
        """
        Upload a new version of an existing document.
        Old version is kept in DB with is_latest=False.
        New version is created with version+1 and is_latest=True.
        """
        old_doc = Document.objects.filter(id=document_id, is_deleted=False).first()
        if not old_doc:
            raise AppException(DocumentCodes.NotFound.DOCUMENT_NOT_FOUND)

        context_id = _context_id_from_doc(old_doc)
        new_key    = _build_s3_key(old_doc.category, context_id, filename, sub_folder or old_doc.sub_folder)
        s3         = _get_s3_client()

        try:
            s3.upload_fileobj(
                file_obj,
                settings.AWS_STORAGE_BUCKET_NAME,
                new_key,
                ExtraArgs={"ContentType": content_type},
            )
            logger.info("New version uploaded: %s", new_key)
        except ClientError as e:
            logger.error("S3 update upload failed key=%s: %s", new_key, e)
            raise AppException(DocumentCodes.Error.S3_UPLOAD_FAILED)

        with transaction.atomic():
            # Mark all existing versions as not latest
            filter_kwargs = {
                "category":   old_doc.category,
                "org_id":     old_doc.org_id,
                "is_latest":  True,
                "is_deleted": False,
            }
            if old_doc.user_id:
                filter_kwargs["user_id"] = old_doc.user_id
            elif old_doc.project_id:
                filter_kwargs["project_id"] = old_doc.project_id
            elif old_doc.client_id:
                filter_kwargs["client_id"] = old_doc.client_id

            Document.objects.filter(**filter_kwargs).update(is_latest=False)

            # Create new version
            new_doc = Document.objects.create(
                org_id=old_doc.org_id,
                category=old_doc.category,
                user=old_doc.user,
                project=old_doc.project,
                client=old_doc.client,
                file_name=filename,
                s3_key=new_key,
                s3_url=generate_presigned_url(new_key),
                file_size=getattr(file_obj, "size", None),
                content_type=content_type,
                sub_folder=sub_folder or old_doc.sub_folder,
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
        Soft-delete a document record and hard-delete from S3.
        If deleting the latest version, the previous version becomes latest.
        """
        doc = Document.objects.filter(id=document_id, is_deleted=False).first()
        if not doc:
            raise AppException(DocumentCodes.NotFound.DOCUMENT_NOT_FOUND)

        # Delete from S3
        s3 = _get_s3_client()
        try:
            s3.delete_object(Bucket=settings.AWS_STORAGE_BUCKET_NAME, Key=doc.s3_key)
            logger.info("Deleted S3 object: %s", doc.s3_key)
        except ClientError as e:
            logger.error("S3 delete failed key=%s: %s", doc.s3_key, e)
            raise AppException(DocumentCodes.Error.S3_DELETE_FAILED)

        with transaction.atomic():
            was_latest = doc.is_latest
            doc.is_deleted = True
            doc.is_latest  = False
            doc.updated_by = deleted_by
            doc.save(update_fields=["is_deleted", "is_latest", "updated_by", "updated_at"])

            # If deleted version was latest, promote previous version
            if was_latest:
                filter_kwargs = {
                    "category":   doc.category,
                    "org_id":     doc.org_id,
                    "is_deleted": False,
                }
                if doc.user_id:
                    filter_kwargs["user_id"] = doc.user_id
                elif doc.project_id:
                    filter_kwargs["project_id"] = doc.project_id
                elif doc.client_id:
                    filter_kwargs["client_id"] = doc.client_id

                prev = Document.objects.filter(**filter_kwargs).order_by("-version").first()
                if prev:
                    prev.is_latest = True
                    prev.save(update_fields=["is_latest"])
                    logger.info("Promoted version %s as latest", prev.version)

        logger.info("Document soft-deleted id=%s", document_id)
        return str(doc.id)

    # ── List (latest only) ────────────────────────────────────────────────────

    @staticmethod
    def list_documents(category: str, org_id, context_id_field: str, context_id) -> list:
        """List only the latest version of documents for a context."""
        docs = Document.objects.filter(
            category=category,
            org_id=org_id,
            is_deleted=False,
            is_latest=True,
            **{context_id_field: context_id},
        ).order_by("-created_at")

        result = []
        for doc in docs:
            fresh_url  = generate_presigned_url(doc.s3_key)
            doc.s3_url = fresh_url
            doc.save(update_fields=["s3_url"])
            result.append(_serialize_doc(doc, fresh_url))
        return result

    # ── Version History ───────────────────────────────────────────────────────

    @staticmethod
    def list_versions(category: str, org_id, context_id_field: str, context_id) -> list:
        """List ALL versions of documents for a context (full audit trail)."""
        docs = Document.objects.filter(
            category=category,
            org_id=org_id,
            is_deleted=False,
            **{context_id_field: context_id},
        ).order_by("-version")

        result = []
        for doc in docs:
            fresh_url  = generate_presigned_url(doc.s3_key)
            doc.s3_url = fresh_url
            doc.save(update_fields=["s3_url"])
            result.append(_serialize_doc(doc, fresh_url))
        return result

    # ── Download (get fresh URL) ──────────────────────────────────────────────

    @staticmethod
    def get_download_url(document_id) -> dict:
        """Generate a fresh pre-signed download URL for a document."""
        doc = Document.objects.filter(id=document_id, is_deleted=False).first()
        if not doc:
            raise AppException(DocumentCodes.NotFound.DOCUMENT_NOT_FOUND)

        fresh_url  = generate_presigned_url(doc.s3_key)
        doc.s3_url = fresh_url
        doc.save(update_fields=["s3_url"])

        return {
            "id":        str(doc.id),
            "file_name": doc.file_name,
            "url":       fresh_url,
            "version":   doc.version,
            "expires_in": "3600 seconds",
        }
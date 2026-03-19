# pulse_app/controller/document_controller.py
"""
Thin HTTP layer for S3 document endpoints.
org_id is resolved internally from user_id / client_id / project_id.

Endpoints:
  POST   /users/:user_id/educational-certificates     → upload edu cert
  GET    /users/:user_id/educational-certificates     → list edu certs
  PUT    /documents/:doc_id/educational-certificates  → replace edu cert
  DELETE /documents/:doc_id/educational-certificate   → delete edu cert

  POST   /projects/:project_id/project-documents      → upload project doc
  GET    /projects/:project_id/project-documents      → list project docs
  PUT    /documents/:doc_id/project-documents         → replace project doc

  POST   /clients/:client_id/client-documents         → upload client doc
  GET    /clients/:client_id/client-documents         → list client docs
  PUT    /documents/:doc_id/client-documents          → replace client doc
"""

import logging

from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.constants.document_codes import DocumentCodes
from pulse_app.model.document import Document
from pulse_app.model.user import User
from pulse_app.model.project import Project
from pulse_app.model.client import Client
from pulse_app.service.s3_service import S3DocumentService
from pulse_app.utils.document_permissions import (
    can_upload, can_edit, can_delete, can_view,
    owns_document, is_admin,
)
from pulse_app.utils.exception_handler import AppException, success_response

logger = logging.getLogger(__name__)

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB


# ── Internal helpers ──────────────────────────────────────────────────────────

def _validate_file(request):
    """Extract and validate file from request.FILES."""
    file_obj = request.FILES.get("file")
    if not file_obj:
        raise AppException(DocumentCodes.Validation.NO_FILE_PROVIDED)
    if file_obj.size > MAX_FILE_SIZE:
        raise AppException(DocumentCodes.Validation.FILE_TOO_LARGE)
    return file_obj


def _get_user_and_org(user_id):
    """Fetch user and resolve org_id from user_id."""
    user = User.objects.filter(
        id=user_id, is_deleted=False
    ).select_related("organization").first()
    if not user or not user.organization_id:
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)
    return user, str(user.organization_id)


def _get_project_and_org(project_id):
    """Fetch project and resolve org_id from project_id."""
    project = Project.objects.filter(id=project_id, is_deleted=False).first()
    if not project or not project.organization_id:
        raise AppException(DocumentCodes.NotFound.DOCUMENT_NOT_FOUND)
    return project, str(project.organization_id)


def _get_client_and_org(client_id):
    """Fetch client and resolve org_id from client_id."""
    client = Client.objects.filter(id=client_id, is_deleted=False).first()
    if not client or not client.organization_id:
        raise AppException(DocumentCodes.NotFound.DOCUMENT_NOT_FOUND)
    return client, str(client.organization_id)


# ══════════════════════════════════════════════════════════════════════════════
# EDUCATIONAL CERTIFICATES — any authenticated user (own certs only)
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(summary="Upload Educational Certificate", tags=["Documents"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def upload_educational_certificate(request, user_id):
    if not can_upload(request.user, Document.CATEGORY_EDUCATIONAL):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    # Non-admin can only upload their own certs
    if not is_admin(request.user) and str(request.user.id) != str(user_id):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    target_user, org_id = _get_user_and_org(user_id)
    file_obj = _validate_file(request)

    logger.info("upload_educational_certificate user=%s org=%s by=%s", user_id, org_id, request.user.id)

    doc = S3DocumentService.upload_document(
        file_obj=file_obj,
        filename=file_obj.name,
        content_type=file_obj.content_type or "application/octet-stream",
        category=Document.CATEGORY_EDUCATIONAL,
        org_id=org_id,
        context_id=user_id,
        uploaded_by=request.user,
        user=target_user,
    )
    return success_response(DocumentCodes.Success.DOCUMENT_UPLOADED_SUCCESSFULLY, data=_doc_to_dict(doc))


@extend_schema(summary="List Educational Certificates", tags=["Documents"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_educational_certificates(request, user_id):
    if not can_view(request.user, Document.CATEGORY_EDUCATIONAL):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    # Non-admin can only list their own certs
    if not is_admin(request.user) and str(request.user.id) != str(user_id):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    _, org_id = _get_user_and_org(user_id)

    logger.info("list_educational_certificates user=%s org=%s", user_id, org_id)
    docs = S3DocumentService.list_documents(
        category=Document.CATEGORY_EDUCATIONAL,
        org_id=org_id,
        context_id_field="user_id",
        context_id=user_id,
    )
    return success_response(DocumentCodes.Success.DOCUMENT_LISTED_SUCCESSFULLY, data=docs)


@extend_schema(summary="Replace Educational Certificate", tags=["Documents"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def replace_educational_certificate(request, doc_id):
    if not can_edit(request.user, Document.CATEGORY_EDUCATIONAL):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    doc = Document.objects.filter(id=doc_id, is_deleted=False).first()
    if not doc:
        raise AppException(DocumentCodes.NotFound.DOCUMENT_NOT_FOUND)
    if not owns_document(request.user, doc):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    file_obj = _validate_file(request)
    logger.info("replace_educational_certificate doc=%s by=%s", doc_id, request.user.id)

    updated = S3DocumentService.replace_document(
        document_id=doc_id,
        file_obj=file_obj,
        filename=file_obj.name,
        content_type=file_obj.content_type or "application/octet-stream",
        updated_by=request.user,
    )
    return success_response(DocumentCodes.Success.DOCUMENT_UPDATED_SUCCESSFULLY, data=_doc_to_dict(updated))


@extend_schema(summary="Delete Educational Certificate", tags=["Documents"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_educational_certificate(request, doc_id):
    if not can_delete(request.user, Document.CATEGORY_EDUCATIONAL):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    doc = Document.objects.filter(id=doc_id, is_deleted=False).first()
    if not doc:
        raise AppException(DocumentCodes.NotFound.DOCUMENT_NOT_FOUND)
    if not owns_document(request.user, doc):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    logger.info("delete_educational_certificate doc=%s by=%s", doc_id, request.user.id)
    deleted_id = S3DocumentService.delete_document(doc_id, request.user)
    return success_response(DocumentCodes.Success.DOCUMENT_DELETED_SUCCESSFULLY, data={"id": deleted_id})


# ══════════════════════════════════════════════════════════════════════════════
# PROJECT DOCUMENTS — Sales, Finance, Admin only
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(summary="Upload Project Document", tags=["Documents"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def upload_project_document(request, project_id):
    if not can_upload(request.user, Document.CATEGORY_PROJECT):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    project, org_id = _get_project_and_org(project_id)
    file_obj = _validate_file(request)

    logger.info("upload_project_document project=%s org=%s by=%s", project_id, org_id, request.user.id)

    doc = S3DocumentService.upload_document(
        file_obj=file_obj,
        filename=file_obj.name,
        content_type=file_obj.content_type or "application/octet-stream",
        category=Document.CATEGORY_PROJECT,
        org_id=org_id,
        context_id=project_id,
        uploaded_by=request.user,
        project=project,
    )
    return success_response(DocumentCodes.Success.DOCUMENT_UPLOADED_SUCCESSFULLY, data=_doc_to_dict(doc))


@extend_schema(summary="List Project Documents", tags=["Documents"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_project_documents(request, project_id):
    if not can_view(request.user, Document.CATEGORY_PROJECT):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    _, org_id = _get_project_and_org(project_id)

    logger.info("list_project_documents project=%s org=%s", project_id, org_id)
    docs = S3DocumentService.list_documents(
        category=Document.CATEGORY_PROJECT,
        org_id=org_id,
        context_id_field="project_id",
        context_id=project_id,
    )
    return success_response(DocumentCodes.Success.DOCUMENT_LISTED_SUCCESSFULLY, data=docs)


@extend_schema(summary="Replace Project Document", tags=["Documents"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def replace_project_document(request, doc_id):
    if not can_edit(request.user, Document.CATEGORY_PROJECT):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    file_obj = _validate_file(request)
    logger.info("replace_project_document doc=%s by=%s", doc_id, request.user.id)

    updated = S3DocumentService.replace_document(
        document_id=doc_id,
        file_obj=file_obj,
        filename=file_obj.name,
        content_type=file_obj.content_type or "application/octet-stream",
        updated_by=request.user,
    )
    return success_response(DocumentCodes.Success.DOCUMENT_UPDATED_SUCCESSFULLY, data=_doc_to_dict(updated))


# ══════════════════════════════════════════════════════════════════════════════
# CLIENT DOCUMENTS — Sales, Finance, Admin only
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(summary="Upload Client Document", tags=["Documents"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def upload_client_document(request, client_id):
    if not can_upload(request.user, Document.CATEGORY_CLIENT):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    client, org_id = _get_client_and_org(client_id)
    file_obj = _validate_file(request)

    logger.info("upload_client_document client=%s org=%s by=%s", client_id, org_id, request.user.id)

    doc = S3DocumentService.upload_document(
        file_obj=file_obj,
        filename=file_obj.name,
        content_type=file_obj.content_type or "application/octet-stream",
        category=Document.CATEGORY_CLIENT,
        org_id=org_id,
        context_id=client_id,
        uploaded_by=request.user,
        client=client,
    )
    return success_response(DocumentCodes.Success.DOCUMENT_UPLOADED_SUCCESSFULLY, data=_doc_to_dict(doc))


@extend_schema(summary="List Client Documents", tags=["Documents"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_client_documents(request, client_id):
    if not can_view(request.user, Document.CATEGORY_CLIENT):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    _, org_id = _get_client_and_org(client_id)

    logger.info("list_client_documents client=%s org=%s", client_id, org_id)
    docs = S3DocumentService.list_documents(
        category=Document.CATEGORY_CLIENT,
        org_id=org_id,
        context_id_field="client_id",
        context_id=client_id,
    )
    return success_response(DocumentCodes.Success.DOCUMENT_LISTED_SUCCESSFULLY, data=docs)


@extend_schema(summary="Replace Client Document", tags=["Documents"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def replace_client_document(request, doc_id):
    if not can_edit(request.user, Document.CATEGORY_CLIENT):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    file_obj = _validate_file(request)
    logger.info("replace_client_document doc=%s by=%s", doc_id, request.user.id)

    updated = S3DocumentService.replace_document(
        document_id=doc_id,
        file_obj=file_obj,
        filename=file_obj.name,
        content_type=file_obj.content_type or "application/octet-stream",
        updated_by=request.user,
    )
    return success_response(DocumentCodes.Success.DOCUMENT_UPDATED_SUCCESSFULLY, data=_doc_to_dict(updated))


# ── Shared response helper ────────────────────────────────────────────────────

def _doc_to_dict(doc: Document) -> dict:
    return {
        "id":           str(doc.id),
        "file_name":    doc.file_name,
        "url":          doc.s3_url,
        "file_size":    doc.file_size,
        "content_type": doc.content_type,
        "category":     doc.category,
        "uploaded_by":  str(doc.uploaded_by_id) if doc.uploaded_by_id else None,
        "created_at":   doc.created_at.isoformat(),
        "updated_at":   doc.updated_at.isoformat(),
    }
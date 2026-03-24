# pulse_app/controller/document_controller.py
"""
SOW Document endpoints with role-based permissions and version history.

CLIENT SOW (Admin / Sales / Finance):
  POST   /client-docs/{client_id}/upload    → upload
  GET    /client-docs/{client_id}/list      → list latest
  GET    /client-docs/{client_id}/versions  → version history
  PUT    /client-docs/{doc_id}/update       → update (new version)
  GET    /client-docs/{doc_id}/download     → download URL
  DELETE /client-docs/{doc_id}/delete       → delete

PROJECT SOW (Admin / Sales / Finance):
  POST   /project-docs/{project_id}/upload    → upload
  GET    /project-docs/{project_id}/list      → list latest
  GET    /project-docs/{project_id}/versions  → version history
  PUT    /project-docs/{doc_id}/update        → update (new version)
  GET    /project-docs/{doc_id}/download      → download URL
  DELETE /project-docs/{doc_id}/delete        → delete
"""

import logging

from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.constants.document_codes import DocumentCodes
from pulse_app.model.document import Document
from pulse_app.model.project import Project
from pulse_app.model.client import Client
from pulse_app.service.s3_service import S3DocumentService
from pulse_app.utils.document_permissions import (
    can_upload_client_sow,
    can_view_client_sow,
    can_update_client_sow,
    can_delete_client_sow,
    can_download_client_sow,
    can_view_client_sow_versions,
    can_upload_project_sow,
    can_view_project_sow,
    can_update_project_sow,
    can_delete_project_sow,
    can_download_project_sow,
    can_view_project_sow_versions,
)
from pulse_app.utils.exception_handler import AppException, success_response

logger = logging.getLogger(__name__)

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB


# ── Private Helpers ───────────────────────────────────────────────────────────

def _raise_if(condition: bool, code: str):
    """Raise AppException when condition is True."""
    if condition:
        raise AppException(code)


def _assert_permission(condition: bool):
    """Raise permission denied when condition is False."""
    _raise_if(not condition, DocumentCodes.Validation.PERMISSION_DENIED)


def _validate_file(request):
    """Extract and validate uploaded file from request."""
    file_obj = request.FILES.get("file")
    _raise_if(not file_obj,                      DocumentCodes.Validation.NO_FILE_PROVIDED)
    _raise_if(file_obj.size > MAX_FILE_SIZE,      DocumentCodes.Validation.FILE_TOO_LARGE)
    return file_obj


def _get_change_note(request):
    """Extract optional change note from form-data."""
    return request.POST.get("change_note", None)


def _get_project_and_org(project_id) -> tuple:
    """Fetch project and resolve org_id. Raises on not found."""
    project = Project.objects.filter(id=project_id, is_deleted=False).first()
    _raise_if(
        not project or not project.organization_id,
        DocumentCodes.NotFound.DOCUMENT_NOT_FOUND,
    )
    return project, str(project.organization_id)


def _get_client_and_org(client_id) -> tuple:
    """Fetch client and resolve org_id. Raises on not found."""
    client = Client.objects.filter(id=client_id, is_deleted=False).first()
    _raise_if(
        not client or not client.organization_id,
        DocumentCodes.NotFound.DOCUMENT_NOT_FOUND,
    )
    return client, str(client.organization_id)


def _doc_to_dict(doc: Document) -> dict:
    """Serialize Document instance to response dict."""
    return {
        "id":           str(doc.id),
        "file_name":    doc.file_name,
        "url":          doc.s3_url,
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


# ══════════════════════════════════════════════════════════════════════════════
# CLIENT SOW DOCUMENTS
# Admin / Sales / Finance only
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Upload Client SOW Document",
    tags=["Documents - Client SOW"],
    description="Attach a SOW document to a client. form-data: file (required), change_note (optional)",
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def upload_client_document(request, client_id):
    _assert_permission(can_upload_client_sow(request.user))

    client, org_id = _get_client_and_org(client_id)
    file_obj       = _validate_file(request)
    change_note    = _get_change_note(request)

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
        change_note=change_note,
    )
    return success_response(
        DocumentCodes.Success.DOCUMENT_UPLOADED_SUCCESSFULLY,
        data=_doc_to_dict(doc),
    )


@extend_schema(summary="List Client SOW Documents (Latest)", tags=["Documents - Client SOW"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_client_documents(request, client_id):
    _assert_permission(can_view_client_sow(request.user))

    _, org_id = _get_client_and_org(client_id)

    logger.info("list_client_documents client=%s org=%s", client_id, org_id)

    return success_response(
        DocumentCodes.Success.DOCUMENT_LISTED_SUCCESSFULLY,
        data=S3DocumentService.list_documents(
            category=Document.CATEGORY_CLIENT,
            org_id=org_id,
            context_id_field="client_id",
            context_id=client_id,
        ),
    )


@extend_schema(summary="Client SOW Version History", tags=["Documents - Client SOW"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_client_document_versions(request, client_id):
    _assert_permission(can_view_client_sow_versions(request.user))

    _, org_id = _get_client_and_org(client_id)

    logger.info("list_client_document_versions client=%s org=%s", client_id, org_id)

    return success_response(
        DocumentCodes.Success.DOCUMENT_VERSION_LISTED,
        data=S3DocumentService.list_versions(
            category=Document.CATEGORY_CLIENT,
            org_id=org_id,
            context_id_field="client_id",
            context_id=client_id,
        ),
    )


@extend_schema(
    summary="Update Client SOW Document (New Version)",
    tags=["Documents - Client SOW"],
    description="Upload new version of client SOW. Previous version preserved for audit. form-data: file (required), change_note (optional)",
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_client_document(request, doc_id):
    _assert_permission(can_update_client_sow(request.user))

    file_obj    = _validate_file(request)
    change_note = _get_change_note(request)

    logger.info("update_client_document doc=%s by=%s", doc_id, request.user.id)

    return success_response(
        DocumentCodes.Success.DOCUMENT_UPDATED_SUCCESSFULLY,
        data=_doc_to_dict(
            S3DocumentService.update_document(
                document_id=doc_id,
                file_obj=file_obj,
                filename=file_obj.name,
                content_type=file_obj.content_type or "application/octet-stream",
                updated_by=request.user,
                change_note=change_note,
            )
        ),
    )


@extend_schema(summary="Download Client SOW Document", tags=["Documents - Client SOW"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def download_client_document(request, doc_id):
    _assert_permission(can_download_client_sow(request.user))

    logger.info("download_client_document doc=%s by=%s", doc_id, request.user.id)

    return success_response(
        DocumentCodes.Success.DOCUMENT_DOWNLOADED,
        data=S3DocumentService.get_download_url(doc_id),
    )


@extend_schema(summary="Delete Client SOW Document", tags=["Documents - Client SOW"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_client_document(request, doc_id):
    _assert_permission(can_delete_client_sow(request.user))

    logger.info("delete_client_document doc=%s by=%s", doc_id, request.user.id)

    return success_response(
        DocumentCodes.Success.DOCUMENT_DELETED_SUCCESSFULLY,
        data={"id": S3DocumentService.delete_document(doc_id, request.user)},
    )


# ══════════════════════════════════════════════════════════════════════════════
# PROJECT SOW DOCUMENTS
# Admin / Sales / Finance only
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Upload Project SOW Document",
    tags=["Documents - Project SOW"],
    description="Attach a SOW document to a project. form-data: file (required), change_note (optional)",
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def upload_project_document(request, project_id):
    _assert_permission(can_upload_project_sow(request.user))

    project, org_id = _get_project_and_org(project_id)
    file_obj        = _validate_file(request)
    change_note     = _get_change_note(request)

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
        change_note=change_note,
    )
    return success_response(
        DocumentCodes.Success.DOCUMENT_UPLOADED_SUCCESSFULLY,
        data=_doc_to_dict(doc),
    )


@extend_schema(summary="List Project SOW Documents (Latest)", tags=["Documents - Project SOW"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_project_documents(request, project_id):
    _assert_permission(can_view_project_sow(request.user))

    _, org_id = _get_project_and_org(project_id)

    logger.info("list_project_documents project=%s org=%s", project_id, org_id)

    return success_response(
        DocumentCodes.Success.DOCUMENT_LISTED_SUCCESSFULLY,
        data=S3DocumentService.list_documents(
            category=Document.CATEGORY_PROJECT,
            org_id=org_id,
            context_id_field="project_id",
            context_id=project_id,
        ),
    )


@extend_schema(summary="Project SOW Version History", tags=["Documents - Project SOW"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_project_document_versions(request, project_id):
    _assert_permission(can_view_project_sow_versions(request.user))

    _, org_id = _get_project_and_org(project_id)

    logger.info("list_project_document_versions project=%s org=%s", project_id, org_id)

    return success_response(
        DocumentCodes.Success.DOCUMENT_VERSION_LISTED,
        data=S3DocumentService.list_versions(
            category=Document.CATEGORY_PROJECT,
            org_id=org_id,
            context_id_field="project_id",
            context_id=project_id,
        ),
    )


@extend_schema(
    summary="Update Project SOW Document (New Version)",
    tags=["Documents - Project SOW"],
    description="Upload new version of project SOW. Previous version preserved for audit. form-data: file (required), change_note (optional)",
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project_document(request, doc_id):
    _assert_permission(can_update_project_sow(request.user))

    file_obj    = _validate_file(request)
    change_note = _get_change_note(request)

    logger.info("update_project_document doc=%s by=%s", doc_id, request.user.id)

    return success_response(
        DocumentCodes.Success.DOCUMENT_UPDATED_SUCCESSFULLY,
        data=_doc_to_dict(
            S3DocumentService.update_document(
                document_id=doc_id,
                file_obj=file_obj,
                filename=file_obj.name,
                content_type=file_obj.content_type or "application/octet-stream",
                updated_by=request.user,
                change_note=change_note,
            )
        ),
    )


@extend_schema(summary="Download Project SOW Document", tags=["Documents - Project SOW"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def download_project_document(request, doc_id):
    _assert_permission(can_download_project_sow(request.user))

    logger.info("download_project_document doc=%s by=%s", doc_id, request.user.id)

    return success_response(
        DocumentCodes.Success.DOCUMENT_DOWNLOADED,
        data=S3DocumentService.get_download_url(doc_id),
    )


@extend_schema(summary="Delete Project SOW Document", tags=["Documents - Project SOW"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_project_document(request, doc_id):
    _assert_permission(can_delete_project_sow(request.user))

    logger.info("delete_project_document doc=%s by=%s", doc_id, request.user.id)

    return success_response(
        DocumentCodes.Success.DOCUMENT_DELETED_SUCCESSFULLY,
        data={"id": S3DocumentService.delete_document(doc_id, request.user)},
    )
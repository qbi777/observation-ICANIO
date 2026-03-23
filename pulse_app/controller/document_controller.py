# pulse_app/controller/document_controller.py
"""
Document endpoints with role-based permissions and version history.

EDUCATIONAL CERTIFICATES (any user — own docs only):
  POST   /user-docs/{user_id}/educational-certificates          → upload
  GET    /user-docs/{user_id}/educational-certificates/list     → list latest
  GET    /user-docs/{user_id}/educational-certificates/versions → version history
  PUT    /edu-docs/{doc_id}/update                              → update (new version)
  GET    /edu-docs/{doc_id}/download                            → download URL
  DELETE /edu-docs/{doc_id}/delete                              → delete

CLIENT SOW (Sales/Finance/Admin):
  POST   /client-docs/{client_id}/upload                        → upload
  GET    /client-docs/{client_id}/list                          → list latest
  GET    /client-docs/{client_id}/versions                      → version history
  PUT    /client-docs/{doc_id}/update                           → update (new version)
  GET    /client-docs/{doc_id}/download                         → download URL
  DELETE /client-docs/{doc_id}/delete                           → delete

PROJECT SOW (Sales/Finance/Admin):
  POST   /project-docs/{project_id}/upload                      → upload
  GET    /project-docs/{project_id}/list                        → list latest
  GET    /project-docs/{project_id}/versions                    → version history
  PUT    /project-docs/{doc_id}/update                          → update (new version)
  GET    /project-docs/{doc_id}/download                        → download URL
  DELETE /project-docs/{doc_id}/delete                          → delete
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
    is_admin, owns_document,
    can_upload_edu, can_view_edu, can_update_edu,
    can_delete_edu, can_download_edu,
    can_upload_client_sow, can_view_client_sow,
    can_update_client_sow, can_delete_client_sow,
    can_download_client_sow, can_view_client_sow_versions,
    can_upload_project_sow, can_view_project_sow,
    can_update_project_sow, can_delete_project_sow,
    can_download_project_sow, can_view_project_sow_versions,
)
from pulse_app.utils.exception_handler import AppException, success_response

logger = logging.getLogger(__name__)

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB


# ── Internal helpers ──────────────────────────────────────────────────────────

def _validate_file(request):
    file_obj = request.FILES.get("file")
    if not file_obj:
        raise AppException(DocumentCodes.Validation.NO_FILE_PROVIDED)
    if file_obj.size > MAX_FILE_SIZE:
        raise AppException(DocumentCodes.Validation.FILE_TOO_LARGE)
    return file_obj


def _get_sub_folder(request):
    sub_folder = request.POST.get("sub_folder", "Schooling")
    return sub_folder if sub_folder in ("Schooling", "University") else "Schooling"


def _get_change_note(request):
    return request.POST.get("change_note", None)


def _get_user_and_org(user_id):
    user = User.objects.filter(id=user_id, is_deleted=False).select_related("organization").first()
    if not user or not user.organization_id:
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)
    return user, str(user.organization_id)


def _get_project_and_org(project_id):
    project = Project.objects.filter(id=project_id, is_deleted=False).first()
    if not project or not project.organization_id:
        raise AppException(DocumentCodes.NotFound.DOCUMENT_NOT_FOUND)
    return project, str(project.organization_id)


def _get_client_and_org(client_id):
    client = Client.objects.filter(id=client_id, is_deleted=False).first()
    if not client or not client.organization_id:
        raise AppException(DocumentCodes.NotFound.DOCUMENT_NOT_FOUND)
    return client, str(client.organization_id)


def _doc_to_dict(doc: Document) -> dict:
    return {
        "id":           str(doc.id),
        "file_name":    doc.file_name,
        "url":          doc.s3_url,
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


# ══════════════════════════════════════════════════════════════════════════════
# EDUCATIONAL CERTIFICATES
# Any authenticated user — own documents only
# Admin — all users' documents
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(summary="Upload Educational Certificate", tags=["Documents - Educational"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def upload_educational_certificate(request, user_id):
    """
    form-data:
      file        → required
      sub_folder  → "Schooling" or "University" (default: Schooling)
      change_note → optional description
    """
    if not can_upload_edu(request.user):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)
    if not is_admin(request.user) and str(request.user.id) != str(user_id):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    target_user, org_id = _get_user_and_org(user_id)
    file_obj   = _validate_file(request)
    sub_folder = _get_sub_folder(request)
    change_note = _get_change_note(request)

    logger.info("upload_educational_certificate user=%s sub_folder=%s", user_id, sub_folder)

    doc = S3DocumentService.upload_document(
        file_obj=file_obj,
        filename=file_obj.name,
        content_type=file_obj.content_type or "application/octet-stream",
        category=Document.CATEGORY_EDUCATIONAL,
        org_id=org_id,
        context_id=user_id,
        uploaded_by=request.user,
        user=target_user,
        sub_folder=sub_folder,
        change_note=change_note,
    )
    return success_response(DocumentCodes.Success.DOCUMENT_UPLOADED_SUCCESSFULLY, data=_doc_to_dict(doc))


@extend_schema(summary="List Educational Certificates (Latest)", tags=["Documents - Educational"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_educational_certificates(request, user_id):
    if not can_view_edu(request.user):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)
    if not is_admin(request.user) and str(request.user.id) != str(user_id):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    _, org_id = _get_user_and_org(user_id)
    docs = S3DocumentService.list_documents(
        category=Document.CATEGORY_EDUCATIONAL,
        org_id=org_id,
        context_id_field="user_id",
        context_id=user_id,
    )
    return success_response(DocumentCodes.Success.DOCUMENT_LISTED_SUCCESSFULLY, data=docs)


@extend_schema(summary="Educational Certificates Version History", tags=["Documents - Educational"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_educational_certificate_versions(request, user_id):
    if not can_view_edu(request.user):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)
    if not is_admin(request.user) and str(request.user.id) != str(user_id):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    _, org_id = _get_user_and_org(user_id)
    docs = S3DocumentService.list_versions(
        category=Document.CATEGORY_EDUCATIONAL,
        org_id=org_id,
        context_id_field="user_id",
        context_id=user_id,
    )
    return success_response(DocumentCodes.Success.DOCUMENT_VERSION_LISTED, data=docs)


@extend_schema(summary="Update Educational Certificate (New Version)", tags=["Documents - Educational"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_educational_certificate(request, doc_id):
    """
    form-data:
      file        → required (new file)
      sub_folder  → "Schooling" or "University"
      change_note → what changed in this version
    """
    if not can_update_edu(request.user):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    doc = Document.objects.filter(id=doc_id, is_deleted=False).first()
    if not doc:
        raise AppException(DocumentCodes.NotFound.DOCUMENT_NOT_FOUND)
    if not owns_document(request.user, doc):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    file_obj    = _validate_file(request)
    sub_folder  = _get_sub_folder(request)
    change_note = _get_change_note(request)

    updated = S3DocumentService.update_document(
        document_id=doc_id,
        file_obj=file_obj,
        filename=file_obj.name,
        content_type=file_obj.content_type or "application/octet-stream",
        updated_by=request.user,
        sub_folder=sub_folder,
        change_note=change_note,
    )
    return success_response(DocumentCodes.Success.DOCUMENT_UPDATED_SUCCESSFULLY, data=_doc_to_dict(updated))


@extend_schema(summary="Download Educational Certificate", tags=["Documents - Educational"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def download_educational_certificate(request, doc_id):
    if not can_download_edu(request.user):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    doc = Document.objects.filter(id=doc_id, is_deleted=False).first()
    if not doc:
        raise AppException(DocumentCodes.NotFound.DOCUMENT_NOT_FOUND)
    if not owns_document(request.user, doc):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    data = S3DocumentService.get_download_url(doc_id)
    return success_response(DocumentCodes.Success.DOCUMENT_DOWNLOADED, data=data)


@extend_schema(summary="Delete Educational Certificate", tags=["Documents - Educational"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_educational_certificate(request, doc_id):
    if not can_delete_edu(request.user):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    doc = Document.objects.filter(id=doc_id, is_deleted=False).first()
    if not doc:
        raise AppException(DocumentCodes.NotFound.DOCUMENT_NOT_FOUND)
    if not owns_document(request.user, doc):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    deleted_id = S3DocumentService.delete_document(doc_id, request.user)
    return success_response(DocumentCodes.Success.DOCUMENT_DELETED_SUCCESSFULLY, data={"id": deleted_id})


# ══════════════════════════════════════════════════════════════════════════════
# CLIENT SOW DOCUMENTS
# Sales/Finance: upload, download, delete
# Admin: all operations + version history
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(summary="Upload Client SOW Document", tags=["Documents - Client SOW"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def upload_client_document(request, client_id):
    """
    form-data:
      file        → required
      change_note → optional
    """
    if not can_upload_client_sow(request.user):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    client, org_id = _get_client_and_org(client_id)
    file_obj    = _validate_file(request)
    change_note = _get_change_note(request)

    logger.info("upload_client_document client=%s by=%s", client_id, request.user.id)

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
    return success_response(DocumentCodes.Success.DOCUMENT_UPLOADED_SUCCESSFULLY, data=_doc_to_dict(doc))


@extend_schema(summary="List Client SOW Documents (Latest)", tags=["Documents - Client SOW"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_client_documents(request, client_id):
    if not can_view_client_sow(request.user):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    _, org_id = _get_client_and_org(client_id)
    docs = S3DocumentService.list_documents(
        category=Document.CATEGORY_CLIENT,
        org_id=org_id,
        context_id_field="client_id",
        context_id=client_id,
    )
    return success_response(DocumentCodes.Success.DOCUMENT_LISTED_SUCCESSFULLY, data=docs)


@extend_schema(summary="Client SOW Version History", tags=["Documents - Client SOW"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_client_document_versions(request, client_id):
    if not can_view_client_sow_versions(request.user):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    _, org_id = _get_client_and_org(client_id)
    docs = S3DocumentService.list_versions(
        category=Document.CATEGORY_CLIENT,
        org_id=org_id,
        context_id_field="client_id",
        context_id=client_id,
    )
    return success_response(DocumentCodes.Success.DOCUMENT_VERSION_LISTED, data=docs)


@extend_schema(summary="Update Client SOW Document (New Version)", tags=["Documents - Client SOW"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_client_document(request, doc_id):
    """
    form-data:
      file        → required (new file)
      change_note → what changed in this version
    """
    if not can_update_client_sow(request.user):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    file_obj    = _validate_file(request)
    change_note = _get_change_note(request)

    updated = S3DocumentService.update_document(
        document_id=doc_id,
        file_obj=file_obj,
        filename=file_obj.name,
        content_type=file_obj.content_type or "application/octet-stream",
        updated_by=request.user,
        change_note=change_note,
    )
    return success_response(DocumentCodes.Success.DOCUMENT_UPDATED_SUCCESSFULLY, data=_doc_to_dict(updated))


@extend_schema(summary="Download Client SOW Document", tags=["Documents - Client SOW"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def download_client_document(request, doc_id):
    if not can_download_client_sow(request.user):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    data = S3DocumentService.get_download_url(doc_id)
    return success_response(DocumentCodes.Success.DOCUMENT_DOWNLOADED, data=data)


@extend_schema(summary="Delete Client SOW Document", tags=["Documents - Client SOW"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_client_document(request, doc_id):
    if not can_delete_client_sow(request.user):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    deleted_id = S3DocumentService.delete_document(doc_id, request.user)
    return success_response(DocumentCodes.Success.DOCUMENT_DELETED_SUCCESSFULLY, data={"id": deleted_id})


# ══════════════════════════════════════════════════════════════════════════════
# PROJECT SOW DOCUMENTS
# Sales/Finance: upload, download, delete
# Admin: all operations + version history
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(summary="Upload Project SOW Document", tags=["Documents - Project SOW"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def upload_project_document(request, project_id):
    """
    form-data:
      file        → required
      change_note → optional
    """
    if not can_upload_project_sow(request.user):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    project, org_id = _get_project_and_org(project_id)
    file_obj    = _validate_file(request)
    change_note = _get_change_note(request)

    logger.info("upload_project_document project=%s by=%s", project_id, request.user.id)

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
    return success_response(DocumentCodes.Success.DOCUMENT_UPLOADED_SUCCESSFULLY, data=_doc_to_dict(doc))


@extend_schema(summary="List Project SOW Documents (Latest)", tags=["Documents - Project SOW"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_project_documents(request, project_id):
    if not can_view_project_sow(request.user):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    _, org_id = _get_project_and_org(project_id)
    docs = S3DocumentService.list_documents(
        category=Document.CATEGORY_PROJECT,
        org_id=org_id,
        context_id_field="project_id",
        context_id=project_id,
    )
    return success_response(DocumentCodes.Success.DOCUMENT_LISTED_SUCCESSFULLY, data=docs)


@extend_schema(summary="Project SOW Version History", tags=["Documents - Project SOW"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_project_document_versions(request, project_id):
    if not can_view_project_sow_versions(request.user):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    _, org_id = _get_project_and_org(project_id)
    docs = S3DocumentService.list_versions(
        category=Document.CATEGORY_PROJECT,
        org_id=org_id,
        context_id_field="project_id",
        context_id=project_id,
    )
    return success_response(DocumentCodes.Success.DOCUMENT_VERSION_LISTED, data=docs)


@extend_schema(summary="Update Project SOW Document (New Version)", tags=["Documents - Project SOW"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project_document(request, doc_id):
    """
    form-data:
      file        → required (new file)
      change_note → what changed in this version
    """
    if not can_update_project_sow(request.user):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    file_obj    = _validate_file(request)
    change_note = _get_change_note(request)

    updated = S3DocumentService.update_document(
        document_id=doc_id,
        file_obj=file_obj,
        filename=file_obj.name,
        content_type=file_obj.content_type or "application/octet-stream",
        updated_by=request.user,
        change_note=change_note,
    )
    return success_response(DocumentCodes.Success.DOCUMENT_UPDATED_SUCCESSFULLY, data=_doc_to_dict(updated))


@extend_schema(summary="Download Project SOW Document", tags=["Documents - Project SOW"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def download_project_document(request, doc_id):
    if not can_download_project_sow(request.user):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    data = S3DocumentService.get_download_url(doc_id)
    return success_response(DocumentCodes.Success.DOCUMENT_DOWNLOADED, data=data)


@extend_schema(summary="Delete Project SOW Document", tags=["Documents - Project SOW"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_project_document(request, doc_id):
    if not can_delete_project_sow(request.user):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)

    deleted_id = S3DocumentService.delete_document(doc_id, request.user)
    return success_response(DocumentCodes.Success.DOCUMENT_DELETED_SUCCESSFULLY, data={"id": deleted_id})
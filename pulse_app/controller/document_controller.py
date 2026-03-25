# pulse_app/controller/document_controller.py
"""
SOW Document endpoints — single multipart request (file + JSON + note).

REQUEST FORMAT  (multipart/form-data):
  sow_file   : File       (required for upload / update)
  request    : Text/JSON  (optional — future extensibility, e.g. {"tag": "v2"})
  sow_note   : Text       (optional change note)

PERMISSIONS:
  Upload / Update / Delete / Download → Admin, Sales, Finance only
  List / Version history              → Admin, Sales, Finance + all other roles (view-only)

CLIENT SOW:
  POST   /client-docs/<client_id>/upload    → upload
  GET    /client-docs/<client_id>/list      → list latest
  GET    /client-docs/<client_id>/versions  → version history
  PUT    /client-docs/<doc_id>/update       → update (new version)
  GET    /client-docs/<doc_id>/download     → download URL
  DELETE /client-docs/<doc_id>/delete       → delete

PROJECT SOW:
  POST   /project-docs/<project_id>/upload    → upload
  GET    /project-docs/<project_id>/list      → list latest
  GET    /project-docs/<project_id>/versions  → version history
  PUT    /project-docs/<doc_id>/update        → update (new version)
  GET    /project-docs/<doc_id>/download      → download URL
  DELETE /project-docs/<doc_id>/delete        → delete
"""

import json
import logging

from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.constants.document_codes import DocumentCodes
from pulse_app.model.document import Document
from pulse_app.model.project import Project
from pulse_app.model.client import Client
from pulse_app.service.s3_service import S3DocumentService
from pulse_app.utils.exception_handler import AppException, success_response

logger = logging.getLogger(__name__)

MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB (matches UI hint "Max size: 20MB")

# ── Allowed roles ─────────────────────────────────────────────────────────────
# Role names are matched case-insensitively.
_WRITE_ROLES  = {"admin", "sales", "finance"}   # upload / update / delete / download
_ALL_CAN_VIEW = True                            # any authenticated user can list/view


# ── Role helpers ──────────────────────────────────────────────────────────────

def _user_role_name(user) -> str:
    """Return the lowercase role name for the user, or '' if not set."""
    try:
        return (user.role.name or "").strip().lower()
    except AttributeError:
        return ""


def _can_write(user) -> bool:
    """True if user may upload / update / delete / download."""
    return _user_role_name(user) in _WRITE_ROLES


def _can_view(user) -> bool:
    """True if user may list / view version history. All authenticated users."""
    return True  # any authenticated user can view


# ── Private helpers ───────────────────────────────────────────────────────────

def _raise_if(condition: bool, code: str):
    if condition:
        raise AppException(code)


def _assert_write_permission(user):
    _raise_if(not _can_write(user), DocumentCodes.Validation.PERMISSION_DENIED)


def _assert_view_permission(user):
    _raise_if(not _can_view(user), DocumentCodes.Validation.PERMISSION_DENIED)


def _validate_file(request):
    """
    Extract and validate the uploaded file.
    Field name: sow_file  (matches Postman screenshot and UI form)
    """
    file_obj = request.FILES.get("sow_file")
    _raise_if(not file_obj, DocumentCodes.Validation.NO_FILE_PROVIDED)
    _raise_if(file_obj.size > MAX_FILE_SIZE, DocumentCodes.Validation.FILE_TOO_LARGE)
    return file_obj


def _get_change_note(request) -> str | None:
    """
    Extract change note from multipart form-data.
    Field name: sow_note  (matches Postman screenshot)
    Falls back to 'change_note' for backward compatibility.
    """
    return (
        request.POST.get("sow_note")
        or request.POST.get("change_note")
        or None
    )


def _parse_request_json(request) -> dict:
    """
    Optionally parse the 'request' text field as JSON.
    Returns an empty dict if not provided or not valid JSON.
    """
    raw = request.POST.get("request", "").strip()
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return {}


def _get_project_and_org(project_id) -> tuple:
    project = Project.objects.filter(id=project_id, is_deleted=False).first()
    _raise_if(
        not project or not project.organization_id,
        DocumentCodes.NotFound.DOCUMENT_NOT_FOUND,
    )
    return project, str(project.organization_id)


def _get_client_and_org(client_id) -> tuple:
    client = Client.objects.filter(id=client_id, is_deleted=False).first()
    _raise_if(
        not client or not client.organization_id,
        DocumentCodes.NotFound.DOCUMENT_NOT_FOUND,
    )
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
        "version":      doc.version,
        "is_latest":    doc.is_latest,
        "change_note":  doc.change_note,
        "uploaded_by":  str(doc.uploaded_by_id) if doc.uploaded_by_id else None,
        "created_at":   doc.created_at.isoformat(),
        "updated_at":   doc.updated_at.isoformat(),
    }


# ══════════════════════════════════════════════════════════════════════════════
# CLIENT SOW DOCUMENTS
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Upload Client SOW Document",
    tags=["Documents - Client SOW"],
    description=(
        "Multipart form-data upload. Fields:\n"
        "  sow_file  (File, required)\n"
        "  request   (Text/JSON, optional)\n"
        "  sow_note  (Text, optional — change note)\n\n"
        "Allowed roles: Admin, Sales, Finance."
    ),
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def upload_client_document(request, client_id):
    _assert_write_permission(request.user)

    client, org_id = _get_client_and_org(client_id)
    file_obj    = _validate_file(request)
    change_note = _get_change_note(request)
    _parse_request_json(request)  # parsed for future use / validation

    logger.info(
        "upload_client_document client=%s org=%s by=%s role=%s",
        client_id, org_id, request.user.id, _user_role_name(request.user),
    )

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


@extend_schema(
    summary="List Client SOW Documents (Latest)",
    tags=["Documents - Client SOW"],
    description="Returns the latest version of each SOW document for the client. All authenticated users.",
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_client_documents(request, client_id):
    _assert_view_permission(request.user)

    _, org_id = _get_client_and_org(client_id)
    logger.info("list_client_documents client=%s org=%s by=%s", client_id, org_id, request.user.id)

    return success_response(
        DocumentCodes.Success.DOCUMENT_LISTED_SUCCESSFULLY,
        data=S3DocumentService.list_documents(
            category=Document.CATEGORY_CLIENT,
            org_id=org_id,
            context_id_field="client_id",
            context_id=client_id,
        ),
    )


@extend_schema(
    summary="Client SOW Version History",
    tags=["Documents - Client SOW"],
    description="Returns all versions of SOW documents for the client. All authenticated users.",
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_client_document_versions(request, client_id):
    _assert_view_permission(request.user)

    _, org_id = _get_client_and_org(client_id)
    logger.info("list_client_document_versions client=%s org=%s by=%s", client_id, org_id, request.user.id)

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
    description=(
        "Multipart form-data. Upload new version — previous version preserved for audit.\n"
        "Fields: sow_file (required), request (optional JSON), sow_note (optional).\n"
        "Allowed roles: Admin, Sales, Finance."
    ),
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_client_document(request, doc_id):
    _assert_write_permission(request.user)

    file_obj    = _validate_file(request)
    change_note = _get_change_note(request)
    _parse_request_json(request)

    logger.info(
        "update_client_document doc=%s by=%s role=%s",
        doc_id, request.user.id, _user_role_name(request.user),
    )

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


@extend_schema(
    summary="Download Client SOW Document",
    tags=["Documents - Client SOW"],
    description="Generate a pre-signed download URL. Allowed roles: Admin, Sales, Finance.",
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def download_client_document(request, doc_id):
    _assert_write_permission(request.user)

    logger.info(
        "download_client_document doc=%s by=%s role=%s",
        doc_id, request.user.id, _user_role_name(request.user),
    )

    return success_response(
        DocumentCodes.Success.DOCUMENT_DOWNLOADED,
        data=S3DocumentService.get_download_url(doc_id),
    )


@extend_schema(
    summary="Delete Client SOW Document",
    tags=["Documents - Client SOW"],
    description="Soft-delete a client SOW document. Allowed roles: Admin, Sales, Finance.",
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_client_document(request, doc_id):
    _assert_write_permission(request.user)

    logger.info(
        "delete_client_document doc=%s by=%s role=%s",
        doc_id, request.user.id, _user_role_name(request.user),
    )

    return success_response(
        DocumentCodes.Success.DOCUMENT_DELETED_SUCCESSFULLY,
        data={"id": S3DocumentService.delete_document(doc_id, request.user)},
    )


# ══════════════════════════════════════════════════════════════════════════════
# PROJECT SOW DOCUMENTS
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Upload Project SOW Document",
    tags=["Documents - Project SOW"],
    description=(
        "Multipart form-data upload. Fields:\n"
        "  sow_file  (File, required)\n"
        "  request   (Text/JSON, optional)\n"
        "  sow_note  (Text, optional — change note)\n\n"
        "Allowed roles: Admin, Sales, Finance."
    ),
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def upload_project_document(request, project_id):
    _assert_write_permission(request.user)

    project, org_id = _get_project_and_org(project_id)
    file_obj    = _validate_file(request)
    change_note = _get_change_note(request)
    _parse_request_json(request)

    logger.info(
        "upload_project_document project=%s org=%s by=%s role=%s",
        project_id, org_id, request.user.id, _user_role_name(request.user),
    )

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


@extend_schema(
    summary="List Project SOW Documents (Latest)",
    tags=["Documents - Project SOW"],
    description="Returns the latest version of each SOW document for the project. All authenticated users.",
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_project_documents(request, project_id):
    _assert_view_permission(request.user)

    _, org_id = _get_project_and_org(project_id)
    logger.info("list_project_documents project=%s org=%s by=%s", project_id, org_id, request.user.id)

    return success_response(
        DocumentCodes.Success.DOCUMENT_LISTED_SUCCESSFULLY,
        data=S3DocumentService.list_documents(
            category=Document.CATEGORY_PROJECT,
            org_id=org_id,
            context_id_field="project_id",
            context_id=project_id,
        ),
    )


@extend_schema(
    summary="Project SOW Version History",
    tags=["Documents - Project SOW"],
    description="Returns all versions of SOW documents for the project. All authenticated users.",
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_project_document_versions(request, project_id):
    _assert_view_permission(request.user)

    _, org_id = _get_project_and_org(project_id)
    logger.info("list_project_document_versions project=%s org=%s by=%s", project_id, org_id, request.user.id)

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
    description=(
        "Multipart form-data. Upload new version — previous version preserved for audit.\n"
        "Fields: sow_file (required), request (optional JSON), sow_note (optional).\n"
        "Allowed roles: Admin, Sales, Finance."
    ),
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project_document(request, doc_id):
    _assert_write_permission(request.user)

    file_obj    = _validate_file(request)
    change_note = _get_change_note(request)
    _parse_request_json(request)

    logger.info(
        "update_project_document doc=%s by=%s role=%s",
        doc_id, request.user.id, _user_role_name(request.user),
    )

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


@extend_schema(
    summary="Download Project SOW Document",
    tags=["Documents - Project SOW"],
    description="Generate a pre-signed download URL. Allowed roles: Admin, Sales, Finance.",
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def download_project_document(request, doc_id):
    _assert_write_permission(request.user)

    logger.info(
        "download_project_document doc=%s by=%s role=%s",
        doc_id, request.user.id, _user_role_name(request.user),
    )

    return success_response(
        DocumentCodes.Success.DOCUMENT_DOWNLOADED,
        data=S3DocumentService.get_download_url(doc_id),
    )


@extend_schema(
    summary="Delete Project SOW Document",
    tags=["Documents - Project SOW"],
    description="Soft-delete a project SOW document. Allowed roles: Admin, Sales, Finance.",
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_project_document(request, doc_id):
    _assert_write_permission(request.user)

    logger.info(
        "delete_project_document doc=%s by=%s role=%s",
        doc_id, request.user.id, _user_role_name(request.user),
    )

    return success_response(
        DocumentCodes.Success.DOCUMENT_DELETED_SUCCESSFULLY,
        data={"id": S3DocumentService.delete_document(doc_id, request.user)},
    )
"""
pulse_app/controller/document_controller.py

SOW Document endpoints — Client & Project.

All inline dict-building removed — uses document_serializers exclusively:
  - DocumentUploadSerializer / DocumentUpdateSerializer  → validate request fields
  - DocumentResponseSerializer                           → serialize upload/update responses
  - DocumentDownloadResponseSerializer                   → serialize download response
  - enrich_doc_dict()                                    → stamp can_manage on list results

ENDPOINTS
─────────
CLIENT SOW:
  POST   /clients/<client_id>/documents/upload          → upload_client_document
  GET    /clients/<client_id>/documents                 → list_client_documents
  GET    /clients/<client_id>/documents/versions        → list_client_document_versions

PROJECT SOW:
  POST   /projects/<project_id>/documents/upload        → upload_project_document
  GET    /projects/<project_id>/documents               → list_project_documents
  GET    /projects/<project_id>/documents/versions      → list_project_document_versions

SHARED (doc_id is globally unique — no client/project split needed):
  PUT    /documents/<doc_id>/update                     → update_document
  GET    /documents/<doc_id>/download                   → download_document
  DELETE /documents/<doc_id>/delete                     → delete_document

PERMISSIONS:
  Admin, Sales, Finance  → upload, update, delete, download, view
  All other roles        → view + download only
"""
import logging

from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.constants.document_codes import DocumentCodes
from pulse_app.model.document import Document
from pulse_app.model.client import Client
from pulse_app.model.project import Project
from pulse_app.serializers.document_serializer import (
    DocumentUploadSerializer,
    DocumentUpdateSerializer,
    DocumentResponseSerializer,
    DocumentDownloadResponseSerializer,
    enrich_doc_dict,
)
from pulse_app.service.s3_service import S3DocumentService
from pulse_app.utils.exception_handler import AppException, success_response, validation_error_response

logger = logging.getLogger(__name__)

MAX_FILE_SIZE = 20 * 1024 * 1024    # 20 MB
_WRITE_ROLES  = {"admin", "sales", "finance"}


# ── Permission helpers ────────────────────────────────────────────────────────

def _role_name(user) -> str:
    try:
        return (user.role.name or "").strip().lower()
    except AttributeError:
        return ""


def _can_write(user) -> bool:
    return _role_name(user) in _WRITE_ROLES


def _require_write(user):
    if not _can_write(user):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)


# ── Context helpers ───────────────────────────────────────────────────────────

def _raise_if(condition: bool, code: str):
    if condition:
        raise AppException(code)


def _get_client_and_org(client_id) -> tuple:
    client = Client.objects.filter(id=client_id, is_deleted=False).first()
    _raise_if(not client or not client.organization_id, DocumentCodes.NotFound.DOCUMENT_NOT_FOUND)
    return client, str(client.organization_id)


def _get_project_and_org(project_id) -> tuple:
    project = Project.objects.filter(id=project_id, is_deleted=False).first()
    _raise_if(not project or not project.organization_id, DocumentCodes.NotFound.DOCUMENT_NOT_FOUND)
    return project, str(project.organization_id)


# ── File validation ───────────────────────────────────────────────────────────

def _validate_file(file_obj):
    _raise_if(not file_obj,                    DocumentCodes.Validation.NO_FILE_PROVIDED)
    _raise_if(file_obj.size > MAX_FILE_SIZE,   DocumentCodes.Validation.FILE_TOO_LARGE)


# ── Upload helper (shared by client + project) ────────────────────────────────

def _upload_files(files, change_note, category, org_id, context_id, uploaded_by, client=None, project=None) -> list:
    """
    Upload each file in the list, serialize via DocumentResponseSerializer.
    Returns list of serialized dicts with can_manage=True.
    """
    results = []
    for file_obj in files:
        _validate_file(file_obj)
        doc = S3DocumentService.upload_document(
            file_obj=file_obj,
            filename=file_obj.name,
            content_type=file_obj.content_type or "application/octet-stream",
            category=category,
            org_id=org_id,
            context_id=context_id,
            uploaded_by=uploaded_by,
            client=client,
            project=project,
            change_note=change_note,
        )
        results.append(
            DocumentResponseSerializer(doc, context={"can_manage": True}).data
        )
    return results


# ══════════════════════════════════════════════════════════════════════════════
# CLIENT SOW — UPLOAD
# POST /api/v1/clients/<client_id>/documents/upload
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Upload Client SOW Document(s)",
    tags=["Documents - Client SOW"],
    description=(
        "Upload one or more SOW documents for a client.\n\n"
        "**Content-Type:** `multipart/form-data`\n\n"
        "**Form fields:**\n"
        "- `file` *(required, repeatable)* — PDF / DOC / DOCX, max 20 MB each\n"
        "- `change_note` *(optional)* — applied to all files in this batch\n\n"
        "**Permissions:** Admin / Sales / Finance only.\n\n"
        "S3 path: `Document/Client/<client_id>/<uuid>_<filename>`\n\n"
        "**Response:** `documents[]` with `download_url` and `can_manage`."
    ),
    request=DocumentUploadSerializer,
    parameters=[
        OpenApiParameter("client_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def upload_client_document(request, client_id):
    _require_write(request.user)

    serializer = DocumentUploadSerializer(data=request.POST)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    files = request.FILES.getlist("file")
    _raise_if(not files, DocumentCodes.Validation.NO_FILE_PROVIDED)

    client, org_id = _get_client_and_org(client_id)
    change_note    = serializer.validated_data.get("change_note")

    logger.info("upload_client_document client=%s by=%s count=%d",
                client_id, request.user.id, len(files))

    uploaded = _upload_files(
        files=files,
        change_note=change_note,
        category=Document.CATEGORY_CLIENT,
        org_id=org_id,
        context_id=str(client_id),
        uploaded_by=request.user,
        client=client,
    )
    return success_response(
        DocumentCodes.Success.DOCUMENT_UPLOADED_SUCCESSFULLY,
        data={"documents": uploaded},
    )


# ══════════════════════════════════════════════════════════════════════════════
# CLIENT SOW — LIST
# GET /api/v1/clients/<client_id>/documents
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="List Client SOW Documents",
    tags=["Documents - Client SOW"],
    description=(
        "Fetch the **latest version** of each SOW document for a client.\n\n"
        "Each document includes:\n"
        "- `download_url` — pre-signed S3 URL (1 hr expiry)\n"
        "- `can_manage` — `true` for Admin/Sales/Finance\n"
        "- `doc_type` — always `SOW`\n\n"
        "**Permissions:** All authenticated users."
    ),
    parameters=[
        OpenApiParameter("client_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_client_documents(request, client_id):
    client, org_id = _get_client_and_org(client_id)

    logger.info("list_client_documents client=%s by=%s", client_id, request.user.id)

    raw  = S3DocumentService.list_documents(
        category=Document.CATEGORY_CLIENT,
        org_id=org_id,
        context_id_field="client_id",
        context_id=client_id,
    )
    docs = [enrich_doc_dict(d, can_manage=_can_write(request.user)) for d in raw]

    return success_response(
        DocumentCodes.Success.DOCUMENT_LISTED_SUCCESSFULLY,
        data={"total": len(docs), "documents": docs},
    )


# ══════════════════════════════════════════════════════════════════════════════
# CLIENT SOW — VERSION HISTORY
# GET /api/v1/clients/<client_id>/documents/versions
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Client SOW Version History",
    tags=["Documents - Client SOW"],
    description=(
        "Fetch **all versions** of SOW documents for a client.\n\n"
        "Older versions have `is_latest: false`. "
        "Every version includes a `download_url`.\n\n"
        "**Permissions:** All authenticated users."
    ),
    parameters=[
        OpenApiParameter("client_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_client_document_versions(request, client_id):
    client, org_id = _get_client_and_org(client_id)

    logger.info("list_client_document_versions client=%s by=%s", client_id, request.user.id)

    raw  = S3DocumentService.list_versions(
        category=Document.CATEGORY_CLIENT,
        org_id=org_id,
        context_id_field="client_id",
        context_id=client_id,
    )
    docs = [enrich_doc_dict(d, can_manage=_can_write(request.user)) for d in raw]

    return success_response(
        DocumentCodes.Success.DOCUMENT_VERSION_LISTED,
        data={"total": len(docs), "documents": docs},
    )


# ══════════════════════════════════════════════════════════════════════════════
# PROJECT SOW — UPLOAD
# POST /api/v1/projects/<project_id>/documents/upload
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Upload Project SOW Document(s)",
    tags=["Documents - Project SOW"],
    description=(
        "Upload one or more SOW documents for a project.\n\n"
        "**Content-Type:** `multipart/form-data`\n\n"
        "**Form fields:**\n"
        "- `file` *(required, repeatable)*\n"
        "- `change_note` *(optional)*\n\n"
        "**Permissions:** Admin / Sales / Finance only.\n\n"
        "S3 path: `SOW/project/<project_id>/<uuid>_<filename>`"
    ),
    request=DocumentUploadSerializer,
    parameters=[
        OpenApiParameter("project_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def upload_project_document(request, project_id):
    _require_write(request.user)

    serializer = DocumentUploadSerializer(data=request.POST)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    files = request.FILES.getlist("file")
    _raise_if(not files, DocumentCodes.Validation.NO_FILE_PROVIDED)

    project, org_id = _get_project_and_org(project_id)
    change_note     = serializer.validated_data.get("change_note")

    logger.info("upload_project_document project=%s by=%s count=%d",
                project_id, request.user.id, len(files))

    uploaded = _upload_files(
        files=files,
        change_note=change_note,
        category=Document.CATEGORY_PROJECT,
        org_id=org_id,
        context_id=str(project_id),
        uploaded_by=request.user,
        project=project,
    )
    return success_response(
        DocumentCodes.Success.DOCUMENT_UPLOADED_SUCCESSFULLY,
        data={"documents": uploaded},
    )


# ══════════════════════════════════════════════════════════════════════════════
# PROJECT SOW — LIST
# GET /api/v1/projects/<project_id>/documents
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="List Project SOW Documents",
    tags=["Documents - Project SOW"],
    description=(
        "Fetch the **latest version** of each SOW document for a project.\n\n"
        "Includes `download_url`, `can_manage`, `doc_type: SOW`.\n\n"
        "**Permissions:** All authenticated users."
    ),
    parameters=[
        OpenApiParameter("project_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_project_documents(request, project_id):
    project, org_id = _get_project_and_org(project_id)

    logger.info("list_project_documents project=%s by=%s", project_id, request.user.id)

    raw  = S3DocumentService.list_documents(
        category=Document.CATEGORY_PROJECT,
        org_id=org_id,
        context_id_field="project_id",
        context_id=project_id,
    )
    docs = [enrich_doc_dict(d, can_manage=_can_write(request.user)) for d in raw]

    return success_response(
        DocumentCodes.Success.DOCUMENT_LISTED_SUCCESSFULLY,
        data={"total": len(docs), "documents": docs},
    )


# ══════════════════════════════════════════════════════════════════════════════
# PROJECT SOW — VERSION HISTORY
# GET /api/v1/projects/<project_id>/documents/versions
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Project SOW Version History",
    tags=["Documents - Project SOW"],
    description=(
        "Fetch **all versions** of SOW documents for a project.\n\n"
        "Every version includes a `download_url`.\n\n"
        "**Permissions:** All authenticated users."
    ),
    parameters=[
        OpenApiParameter("project_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_project_document_versions(request, project_id):
    project, org_id = _get_project_and_org(project_id)

    logger.info("list_project_document_versions project=%s by=%s", project_id, request.user.id)

    raw  = S3DocumentService.list_versions(
        category=Document.CATEGORY_PROJECT,
        org_id=org_id,
        context_id_field="project_id",
        context_id=project_id,
    )
    docs = [enrich_doc_dict(d, can_manage=_can_write(request.user)) for d in raw]

    return success_response(
        DocumentCodes.Success.DOCUMENT_VERSION_LISTED,
        data={"total": len(docs), "documents": docs},
    )


# ══════════════════════════════════════════════════════════════════════════════
# SHARED — UPDATE (new version)
# PUT /api/v1/documents/<doc_id>/update
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Update SOW Document (New Version)",
    tags=["Documents - Shared"],
    description=(
        "Replace an existing SOW document with a new version. "
        "Works for **both** client and project documents.\n\n"
        "**Content-Type:** `multipart/form-data`\n\n"
        "**Form fields:**\n"
        "- `file` *(required)*\n"
        "- `change_note` *(optional)*\n\n"
        "Previous version is preserved with `is_latest: false`.\n\n"
        "**Permissions:** Admin / Sales / Finance only."
    ),
    request=DocumentUpdateSerializer,
    parameters=[
        OpenApiParameter("doc_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_document(request, doc_id):
    _require_write(request.user)

    serializer = DocumentUpdateSerializer(data=request.POST)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    file_obj = request.FILES.get("file")
    _validate_file(file_obj)

    change_note = serializer.validated_data.get("change_note")

    logger.info("update_document doc=%s by=%s", doc_id, request.user.id)

    updated_doc = S3DocumentService.update_document(
        document_id=doc_id,
        file_obj=file_obj,
        filename=file_obj.name,
        content_type=file_obj.content_type or "application/octet-stream",
        updated_by=request.user,
        change_note=change_note,
    )
    return success_response(
        DocumentCodes.Success.DOCUMENT_UPDATED_SUCCESSFULLY,
        data=DocumentResponseSerializer(updated_doc, context={"can_manage": True}).data,
    )


# ══════════════════════════════════════════════════════════════════════════════
# SHARED — DOWNLOAD
# GET /api/v1/documents/<doc_id>/download
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Download SOW Document",
    tags=["Documents - Shared"],
    description=(
        "Get a fresh pre-signed download URL for any SOW document "
        "(client or project).\n\n"
        "**Frontend:** on Download button click → call this → open `download_url` "
        "in a new tab. URL valid for **1 hour**.\n\n"
        "**Permissions:** All authenticated users."
    ),
    parameters=[
        OpenApiParameter("doc_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def download_document(request, doc_id):
    logger.info("download_document doc=%s by=%s", doc_id, request.user.id)

    result     = S3DocumentService.get_download_url(doc_id)
    serializer = DocumentDownloadResponseSerializer(data=result)
    serializer.is_valid()   # plain dict — always valid

    return success_response(
        DocumentCodes.Success.DOCUMENT_DOWNLOADED,
        data=result,
    )


# ══════════════════════════════════════════════════════════════════════════════
# SHARED — DELETE
# DELETE /api/v1/documents/<doc_id>/delete
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Delete SOW Document",
    tags=["Documents - Shared"],
    description=(
        "Delete a SOW document (client or project).\n\n"
        "- DB record soft-deleted\n"
        "- File hard-deleted from S3\n"
        "- Previous version auto-promoted to `is_latest: true` if needed\n\n"
        "**Permissions:** Admin / Sales / Finance only."
    ),
    parameters=[
        OpenApiParameter("doc_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_document(request, doc_id):
    _require_write(request.user)

    logger.info("delete_document doc=%s by=%s", doc_id, request.user.id)

    deleted_id = S3DocumentService.delete_document(doc_id, request.user)
    return success_response(
        DocumentCodes.Success.DOCUMENT_DELETED_SUCCESSFULLY,
        data={"id": deleted_id},
    )
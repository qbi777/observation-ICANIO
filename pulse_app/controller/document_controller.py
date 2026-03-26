# pulse_app/controller/document_controller.py
"""
SOW Document endpoints — Client & Project

Document type is always SOW. All endpoints work identically for both
client and project documents. The frontend uses these endpoints for:

  VIEW PAGE  → list_*_documents     (shows docs with download_url)
             → download_*_document  (called when Download button clicked)

  EDIT PAGE  → upload_*_document    (upload new SOW — single or multiple)
             → update_*_document    (replace existing doc with new version)
             → delete_*_document    (remove a doc)

PERMISSIONS:
  Admin, Sales, Finance  → upload, update, delete, download, view
  All other roles        → view + download only

CLIENT SOW ENDPOINTS:
  POST   /clients/<client_id>/documents/upload          → upload (single or multiple)
  GET    /clients/<client_id>/documents                 → list latest docs
  GET    /clients/<client_id>/documents/versions        → full version history
  PUT    /documents/<doc_id>/update                     → update (new version)
  GET    /documents/<doc_id>/download                   → get pre-signed download URL
  DELETE /documents/<doc_id>/delete                     → soft-delete

PROJECT SOW ENDPOINTS:
  POST   /projects/<project_id>/documents/upload        → upload (single or multiple)
  GET    /projects/<project_id>/documents               → list latest docs
  GET    /projects/<project_id>/documents/versions      → full version history
  PUT    /documents/<doc_id>/update                     → update (new version)
  GET    /documents/<doc_id>/download                   → get pre-signed download URL
  DELETE /documents/<doc_id>/delete                     → soft-delete

NOTE: update and download and delete share the same URL pattern since
      doc_id is globally unique — no need to split by client/project.
"""

import logging

from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.constants.document_codes import DocumentCodes
from pulse_app.model.document import Document
from pulse_app.model.project import Project
from pulse_app.model.client import Client
from pulse_app.service.s3_service import S3DocumentService
from pulse_app.utils.exception_handler import AppException, success_response

logger = logging.getLogger(__name__)

MAX_FILE_SIZE  = 20 * 1024 * 1024   # 20 MB
_WRITE_ROLES   = {"admin", "sales", "finance"}


# ── Permission helpers ────────────────────────────────────────────────────────

def _role_name(user) -> str:
    try:
        return (user.role.name or "").strip().lower()
    except AttributeError:
        return ""


def _can_write(user) -> bool:
    """Admin / Sales / Finance can upload, update, delete."""
    return _role_name(user) in _WRITE_ROLES


def _can_read(user) -> bool:
    """All authenticated users can view and download."""
    return True


# ── Private helpers ───────────────────────────────────────────────────────────

def _raise_if(condition: bool, code: str):
    if condition:
        raise AppException(code)


def _permission_denied():
    raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)


def _validate_file(file_obj):
    """Validate a single uploaded file object."""
    _raise_if(not file_obj, DocumentCodes.Validation.NO_FILE_PROVIDED)
    _raise_if(file_obj.size > MAX_FILE_SIZE, DocumentCodes.Validation.FILE_TOO_LARGE)
    return file_obj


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


def _doc_to_dict(doc: Document, can_manage: bool) -> dict:
    """
    Serialize a Document to a response dict.
    can_manage=True  → frontend shows Edit / Delete buttons
    can_manage=False → frontend shows Download button only
    """
    return {
        "id":           str(doc.id),
        "doc_type":     "SOW",                      # always SOW
        "file_name":    doc.file_name,
        "download_url": doc.s3_url,                 # pre-signed URL — use for Download button
        "file_size":    doc.file_size,
        "content_type": doc.content_type,
        "version":      doc.version,
        "is_latest":    doc.is_latest,
        "change_note":  doc.change_note,
        "uploaded_by":  str(doc.uploaded_by_id) if doc.uploaded_by_id else None,
        "can_manage":   can_manage,                 # True → show Edit/Delete; False → Download only
        "created_at":   doc.created_at.isoformat(),
        "updated_at":   doc.updated_at.isoformat(),
    }


def _serialize_doc_list(docs_raw: list, can_manage: bool) -> list:
    """Add can_manage and doc_type to each doc dict returned by S3DocumentService."""
    result = []
    for doc in docs_raw:
        doc["doc_type"]   = "SOW"
        doc["can_manage"] = can_manage
        # rename url → download_url so frontend has a consistent key
        if "url" in doc and "download_url" not in doc:
            doc["download_url"] = doc.pop("url")
        result.append(doc)
    return result


# ══════════════════════════════════════════════════════════════════════════════
# CLIENT SOW — UPLOAD
# POST /api/v1/clients/<client_id>/documents/upload
# Content-Type: multipart/form-data
# Form fields:
#   file        — File  (required, repeat key for multiple files)
#   change_note — Text  (optional)
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Upload Client SOW Document(s)",
    tags=["Documents - Client SOW"],
    description=(
        "Upload one or more SOW documents for a client.\n\n"
        "**Body:** `multipart/form-data`\n"
        "- `file` — File *(repeat this key for multiple files)*\n"
        "- `change_note` — Text *(optional, applied to all uploaded files)*\n\n"
        "**Permissions:** Admin / Sales / Finance only.\n\n"
        "Each uploaded file is stored as `SOW/client/<client_id>/<uuid>_<filename>` in S3. "
        "If a latest version already exists for the same client, the version counter auto-increments.\n\n"
        "**Response:** `documents[]` — list of uploaded doc objects, each with `download_url` and `can_manage`."
    ),
    parameters=[
        OpenApiParameter("client_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def upload_client_document(request, client_id):
    if not _can_write(request.user):
        _permission_denied()

    client, org_id = _get_client_and_org(client_id)
    files          = request.FILES.getlist("file")
    change_note    = request.POST.get("change_note") or None

    _raise_if(not files, DocumentCodes.Validation.NO_FILE_PROVIDED)

    logger.info("upload_client_document client=%s org=%s by=%s count=%d",
                client_id, org_id, request.user.id, len(files))

    uploaded = []
    for file_obj in files:
        _validate_file(file_obj)
        doc = S3DocumentService.upload_document(
            file_obj=file_obj,
            filename=file_obj.name,
            content_type=file_obj.content_type or "application/octet-stream",
            category=Document.CATEGORY_CLIENT,
            org_id=org_id,
            context_id=str(client_id),
            uploaded_by=request.user,
            client=client,
            change_note=change_note,
        )
        uploaded.append(_doc_to_dict(doc, can_manage=True))

    return success_response(
        DocumentCodes.Success.DOCUMENT_UPLOADED_SUCCESSFULLY,
        data={"documents": uploaded},
    )


# ══════════════════════════════════════════════════════════════════════════════
# CLIENT SOW — LIST (VIEW PAGE)
# GET /api/v1/clients/<client_id>/documents
# Returns latest version of each SOW doc — used to populate the View page
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="List Client SOW Documents",
    tags=["Documents - Client SOW"],
    description=(
        "Fetch the latest SOW documents for a client. "
        "Used to populate the **View page** document section.\n\n"
        "Each document includes:\n"
        "- `download_url` — pre-signed S3 URL; pass directly to the **Download button**\n"
        "- `can_manage` — `true` for Admin/Sales/Finance → show Edit/Delete buttons; "
        "`false` for other roles → show Download button only\n"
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

    logger.info("list_client_documents client=%s org=%s by=%s", client_id, org_id, request.user.id)

    raw = S3DocumentService.list_documents(
        category=Document.CATEGORY_CLIENT,
        org_id=org_id,
        context_id_field="client_id",
        context_id=client_id,
    )
    return success_response(
        DocumentCodes.Success.DOCUMENT_LISTED_SUCCESSFULLY,
        data={"documents": _serialize_doc_list(raw, can_manage=_can_write(request.user))},
    )


# ══════════════════════════════════════════════════════════════════════════════
# CLIENT SOW — VERSION HISTORY
# GET /api/v1/clients/<client_id>/documents/versions
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Client SOW Version History",
    tags=["Documents - Client SOW"],
    description=(
        "Fetch all versions of SOW documents for a client (full audit trail).\n\n"
        "Older versions have `is_latest: false`. "
        "Each version still has a `download_url` so historical versions can be downloaded.\n\n"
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

    logger.info("list_client_document_versions client=%s org=%s", client_id, org_id)

    raw = S3DocumentService.list_versions(
        category=Document.CATEGORY_CLIENT,
        org_id=org_id,
        context_id_field="client_id",
        context_id=client_id,
    )
    return success_response(
        DocumentCodes.Success.DOCUMENT_VERSION_LISTED,
        data={"documents": _serialize_doc_list(raw, can_manage=_can_write(request.user))},
    )


# ══════════════════════════════════════════════════════════════════════════════
# PROJECT SOW — UPLOAD
# POST /api/v1/projects/<project_id>/documents/upload
# Content-Type: multipart/form-data
# Form fields:
#   file        — File  (required, repeat key for multiple files)
#   change_note — Text  (optional)
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Upload Project SOW Document(s)",
    tags=["Documents - Project SOW"],
    description=(
        "Upload one or more SOW documents for a project.\n\n"
        "**Body:** `multipart/form-data`\n"
        "- `file` — File *(repeat this key for multiple files)*\n"
        "- `change_note` — Text *(optional)*\n\n"
        "**Permissions:** Admin / Sales / Finance only.\n\n"
        "S3 path: `SOW/project/<project_id>/<uuid>_<filename>`\n\n"
        "**Response:** `documents[]` with `download_url` and `can_manage`."
    ),
    parameters=[
        OpenApiParameter("project_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def upload_project_document(request, project_id):
    if not _can_write(request.user):
        _permission_denied()

    project, org_id = _get_project_and_org(project_id)
    files           = request.FILES.getlist("file")
    change_note     = request.POST.get("change_note") or None

    _raise_if(not files, DocumentCodes.Validation.NO_FILE_PROVIDED)

    logger.info("upload_project_document project=%s org=%s by=%s count=%d",
                project_id, org_id, request.user.id, len(files))

    uploaded = []
    for file_obj in files:
        _validate_file(file_obj)
        doc = S3DocumentService.upload_document(
            file_obj=file_obj,
            filename=file_obj.name,
            content_type=file_obj.content_type or "application/octet-stream",
            category=Document.CATEGORY_PROJECT,
            org_id=org_id,
            context_id=str(project_id),
            uploaded_by=request.user,
            project=project,
            change_note=change_note,
        )
        uploaded.append(_doc_to_dict(doc, can_manage=True))

    return success_response(
        DocumentCodes.Success.DOCUMENT_UPLOADED_SUCCESSFULLY,
        data={"documents": uploaded},
    )


# ══════════════════════════════════════════════════════════════════════════════
# PROJECT SOW — LIST (VIEW PAGE)
# GET /api/v1/projects/<project_id>/documents
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="List Project SOW Documents",
    tags=["Documents - Project SOW"],
    description=(
        "Fetch the latest SOW documents for a project. "
        "Used to populate the **View page** document section.\n\n"
        "Each document includes `download_url`, `can_manage`, and `doc_type: SOW`.\n\n"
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

    logger.info("list_project_documents project=%s org=%s by=%s", project_id, org_id, request.user.id)

    raw = S3DocumentService.list_documents(
        category=Document.CATEGORY_PROJECT,
        org_id=org_id,
        context_id_field="project_id",
        context_id=project_id,
    )
    return success_response(
        DocumentCodes.Success.DOCUMENT_LISTED_SUCCESSFULLY,
        data={"documents": _serialize_doc_list(raw, can_manage=_can_write(request.user))},
    )


# ══════════════════════════════════════════════════════════════════════════════
# PROJECT SOW — VERSION HISTORY
# GET /api/v1/projects/<project_id>/documents/versions
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Project SOW Version History",
    tags=["Documents - Project SOW"],
    description=(
        "Fetch all versions of SOW documents for a project.\n\n"
        "Each version has a `download_url` so any version can be downloaded.\n\n"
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

    logger.info("list_project_document_versions project=%s org=%s", project_id, org_id)

    raw = S3DocumentService.list_versions(
        category=Document.CATEGORY_PROJECT,
        org_id=org_id,
        context_id_field="project_id",
        context_id=project_id,
    )
    return success_response(
        DocumentCodes.Success.DOCUMENT_VERSION_LISTED,
        data={"documents": _serialize_doc_list(raw, can_manage=_can_write(request.user))},
    )


# ══════════════════════════════════════════════════════════════════════════════
# SHARED — UPDATE (EDIT PAGE)
# PUT /api/v1/documents/<doc_id>/update
# Content-Type: multipart/form-data
# Form fields:
#   file        — File  (required — the new version of the document)
#   change_note — Text  (optional — describe what changed)
#
# Works for BOTH client and project documents.
# Previous version is preserved in DB with is_latest=False for audit trail.
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Update SOW Document (New Version)",
    tags=["Documents - Shared"],
    description=(
        "Replace an existing SOW document with a new version. Works for **both** "
        "client and project documents.\n\n"
        "**Body:** `multipart/form-data`\n"
        "- `file` — File *(required — the new file)*\n"
        "- `change_note` — Text *(optional — describe what changed, e.g. 'Revised pricing')*\n\n"
        "The previous version is **preserved** in the database with `is_latest: false` "
        "so the full audit trail is maintained. Version number auto-increments.\n\n"
        "**Permissions:** Admin / Sales / Finance only.\n\n"
        "**Response:** Updated document object with new `version`, `download_url`, and `can_manage`."
    ),
    parameters=[
        OpenApiParameter("doc_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_document(request, doc_id):
    if not _can_write(request.user):
        _permission_denied()

    file_obj    = request.FILES.get("file")
    _validate_file(file_obj)
    change_note = request.POST.get("change_note") or None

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
        data=_doc_to_dict(updated_doc, can_manage=True),
    )


# ══════════════════════════════════════════════════════════════════════════════
# SHARED — DOWNLOAD (VIEW PAGE — Download button)
# GET /api/v1/documents/<doc_id>/download
#
# Works for BOTH client and project documents.
# Returns a fresh pre-signed S3 URL valid for 1 hour.
# Frontend: on Download button click, call this endpoint → open the returned URL.
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Download SOW Document",
    tags=["Documents - Shared"],
    description=(
        "Generate a fresh pre-signed download URL for a SOW document. "
        "Works for **both** client and project documents.\n\n"
        "**Frontend usage (Download button):**\n"
        "1. User clicks Download\n"
        "2. Call `GET /documents/<doc_id>/download`\n"
        "3. Open `response.data.download_url` in a new browser tab\n\n"
        "The URL is valid for **1 hour**. After that, call this endpoint again.\n\n"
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

    result = S3DocumentService.get_download_url(doc_id)

    # Rename url → download_url for consistency
    if "url" in result and "download_url" not in result:
        result["download_url"] = result.pop("url")

    return success_response(
        DocumentCodes.Success.DOCUMENT_DOWNLOADED,
        data=result,
    )


# ══════════════════════════════════════════════════════════════════════════════
# SHARED — DELETE (EDIT PAGE)
# DELETE /api/v1/documents/<doc_id>/delete
#
# Works for BOTH client and project documents.
# Soft-deletes DB record + hard-deletes from S3.
# If deleted doc was is_latest, previous version is promoted to is_latest=True.
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Delete SOW Document",
    tags=["Documents - Shared"],
    description=(
        "Delete a SOW document. Works for **both** client and project documents.\n\n"
        "- DB record is soft-deleted (`is_deleted=True`)\n"
        "- File is **hard-deleted** from S3\n"
        "- If the deleted document was the latest version, the previous version "
        "is automatically promoted to `is_latest: true`\n\n"
        "**Permissions:** Admin / Sales / Finance only."
    ),
    parameters=[
        OpenApiParameter("doc_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_document(request, doc_id):
    if not _can_write(request.user):
        _permission_denied()

    logger.info("delete_document doc=%s by=%s", doc_id, request.user.id)

    deleted_id = S3DocumentService.delete_document(doc_id, request.user)
    return success_response(
        DocumentCodes.Success.DOCUMENT_DELETED_SUCCESSFULLY,
        data={"id": deleted_id},
    )


# ══════════════════════════════════════════════════════════════════════════════
# BACKWARD COMPATIBILITY ALIASES
# The old function names are kept so any existing code that imports them
# still works without changes.
# ══════════════════════════════════════════════════════════════════════════════

upload_client_document        = upload_client_document   # noqa — already defined above
list_client_documents         = list_client_documents    # noqa
list_client_document_versions = list_client_document_versions  # noqa

upload_project_document        = upload_project_document   # noqa
list_project_documents         = list_project_documents    # noqa
list_project_document_versions = list_project_document_versions  # noqa

# Shared — replaces update_client_document, update_project_document,
#           download_client_document, download_project_document,
#           delete_client_document, delete_project_document
update_client_document   = update_document   # noqa
update_project_document  = update_document   # noqa
download_client_document = download_document  # noqa
download_project_document = download_document  # noqa
delete_client_document   = delete_document   # noqa
delete_project_document  = delete_document   # noqa
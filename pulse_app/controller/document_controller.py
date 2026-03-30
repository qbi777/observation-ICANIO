# pulse_app/controller/document_controller.py
"""
Shared SOW document endpoints — work for BOTH client and project documents.
The doc_id is globally unique so no scoping needed.

ROUTES (registered in base_controller.py):
  Client SOW:
    POST  /clients/<client_id>/documents/upload    → upload_client_document
    GET   /clients/<client_id>/documents           → list_client_documents
    GET   /clients/<client_id>/documents/versions  → list_client_document_versions

  Project SOW:
    POST  /projects/<project_id>/documents/upload    → upload_project_document
    GET   /projects/<project_id>/documents           → list_project_documents
    GET   /projects/<project_id>/documents/versions  → list_project_document_versions

  Shared (works for both):
    PUT   /documents/<doc_id>/update    → update_document   (new version)
    GET   /documents/<doc_id>/download  → download_document (pre-signed URL)
    DELETE /documents/<doc_id>/delete   → delete_document   (soft-delete + S3)

PERMISSIONS:
  Upload / Update / Download / Delete → Admin, Sales, Finance only
  List / Version history              → all authenticated users
                                        (can_manage=false hides action buttons)

S3 STRUCTURE:
  SOW/client/<client_id>/<uuid>_<filename>
  SOW/project/<project_id>/<uuid>_<filename>

doc_type is always set to Document.DOC_TYPE_SOW ("SOW").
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

MAX_FILE_SIZE = 20 * 1024 * 1024
_WRITE_ROLES  = {"admin", "sales", "finance"}


# ── Permission helpers ────────────────────────────────────────────────────────

def _role_name(user) -> str:
    try:
        return (user.role.name or "").strip().lower()
    except AttributeError:
        return ""


def _can_write(user) -> bool:
    return _role_name(user) in _WRITE_ROLES


def _assert_write(user):
    if not _can_write(user):
        raise AppException(DocumentCodes.Validation.PERMISSION_DENIED)


# ── File helpers ──────────────────────────────────────────────────────────────

def _get_files(request):
    return request.FILES.getlist("sow_file")


def _get_note(request) -> str | None:
    return request.POST.get("sow_note") or request.POST.get("change_note") or None


def _doc_to_dict(doc: Document, can_manage: bool = True) -> dict:
    return {
        "id":           str(doc.id),
        "doc_type":     doc.doc_type,
        "file_name":    doc.file_name,
        "url":          doc.s3_url,
        "s3_key":       doc.s3_key,
        "file_size":    doc.file_size,
        "content_type": doc.content_type,
        "version":      doc.version,
        "is_latest":    doc.is_latest,
        "change_note":  doc.change_note,
        "uploaded_by":  str(doc.uploaded_by_id) if doc.uploaded_by_id else None,
        "can_manage":   can_manage,
        "created_at":   doc.created_at.isoformat(),
        "updated_at":   doc.updated_at.isoformat(),
    }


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


def _build_doc_list(raw_docs: list, user) -> list:
    """Attach can_manage flag to each doc dict returned by S3DocumentService."""
    can_manage = _can_write(user)
    for doc in raw_docs:
        doc["can_manage"] = can_manage
    return raw_docs


# ══════════════════════════════════════════════════════════════════════════════
# CLIENT SOW — Upload
# POST /api/v1/clients/<client_id>/documents/upload
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Upload Client SOW Document(s)",
    tags=["Documents - Client SOW"],
    description=(
        "Upload one or more SOW documents to an existing client.\n\n"
        "**Body:** multipart/form-data\n"
        "- `sow_file` — File (repeat for multiple; PDF/DOC/DOCX ≤ 20 MB)\n"
        "- `sow_note` — Text (optional change note)\n\n"
        "S3 path: `SOW/client/<client_id>/<filename>`\n"
        "doc_type is always set to **SOW**.\n\n"
        "**Allowed:** Admin, Sales, Finance only."
    ),
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def upload_client_document(request, client_id):
    _assert_write(request.user)

    client, org_id = _get_client_and_org(client_id)
    files          = _get_files(request)
    sow_note       = _get_note(request)

    if not files:
        raise AppException(DocumentCodes.Validation.NO_FILE_PROVIDED)

    uploaded = []
    for file_obj in files:
        if file_obj.size > MAX_FILE_SIZE:
            logger.warning("upload_client_document: %s too large — skipped", file_obj.name)
            continue

        logger.info("upload_client_document: client=%s file=%s by=%s",
                    client_id, file_obj.name, request.user.id)

        doc = S3DocumentService.upload_document(
            file_obj=file_obj,
            filename=file_obj.name,
            content_type=file_obj.content_type or "application/octet-stream",
            category=Document.CATEGORY_CLIENT,
            doc_type=Document.DOC_TYPE_SOW,
            org_id=org_id,
            context_id=str(client_id),
            uploaded_by=request.user,
            client=client,
            change_note=sow_note,
            folder_prefix=f"SOW/client/{client_id}",
        )
        uploaded.append(_doc_to_dict(doc, can_manage=True))

    return success_response(
        DocumentCodes.Success.DOCUMENT_UPLOADED_SUCCESSFULLY,
        data=uploaded,
    )


# ══════════════════════════════════════════════════════════════════════════════
# CLIENT SOW — List latest
# GET /api/v1/clients/<client_id>/documents
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="List Client SOW Documents (Latest)",
    tags=["Documents - Client SOW"],
    description=(
        "Returns latest version of each SOW document for the client.\n\n"
        "`can_manage=true` → Admin/Sales/Finance → UI shows Download & Delete buttons.\n"
        "`can_manage=false` → all other roles → view only (eye icon).\n\n"
        "All authenticated users can call this."
    ),
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_client_documents(request, client_id):
    _, org_id = _get_client_and_org(client_id)
    logger.info("list_client_documents: client=%s by=%s", client_id, request.user.id)

    raw_docs = S3DocumentService.list_documents(
        category=Document.CATEGORY_CLIENT,
        org_id=org_id,
        context_id_field="client_id",
        context_id=str(client_id),
    )
    return success_response(
        DocumentCodes.Success.DOCUMENT_LISTED_SUCCESSFULLY,
        data=_build_doc_list(raw_docs, request.user),
    )


# ══════════════════════════════════════════════════════════════════════════════
# CLIENT SOW — Version history
# GET /api/v1/clients/<client_id>/documents/versions
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Client SOW Version History",
    tags=["Documents - Client SOW"],
    description="All versions of SOW documents for a client. All authenticated users.",
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_client_document_versions(request, client_id):
    _, org_id = _get_client_and_org(client_id)
    logger.info("list_client_document_versions: client=%s by=%s", client_id, request.user.id)

    return success_response(
        DocumentCodes.Success.DOCUMENT_VERSION_LISTED,
        data=S3DocumentService.list_versions(
            category=Document.CATEGORY_CLIENT,
            org_id=org_id,
            context_id_field="client_id",
            context_id=str(client_id),
        ),
    )


# ══════════════════════════════════════════════════════════════════════════════
# PROJECT SOW — Upload
# POST /api/v1/projects/<project_id>/documents/upload
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Upload Project SOW Document(s)",
    tags=["Documents - Project SOW"],
    description=(
        "Upload one or more SOW documents to an existing project.\n\n"
        "**Body:** multipart/form-data\n"
        "- `sow_file` — File (repeat for multiple; PDF/DOC/DOCX ≤ 20 MB)\n"
        "- `sow_note` — Text (optional change note)\n\n"
        "S3 path: `SOW/project/<project_id>/<filename>`\n"
        "doc_type is always set to **SOW**.\n\n"
        "**Allowed:** Admin, Sales, Finance only."
    ),
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def upload_project_document(request, project_id):
    _assert_write(request.user)

    project, org_id = _get_project_and_org(project_id)
    files           = _get_files(request)
    sow_note        = _get_note(request)

    if not files:
        raise AppException(DocumentCodes.Validation.NO_FILE_PROVIDED)

    uploaded = []
    for file_obj in files:
        if file_obj.size > MAX_FILE_SIZE:
            logger.warning("upload_project_document: %s too large — skipped", file_obj.name)
            continue

        logger.info("upload_project_document: project=%s file=%s by=%s",
                    project_id, file_obj.name, request.user.id)

        doc = S3DocumentService.upload_document(
            file_obj=file_obj,
            filename=file_obj.name,
            content_type=file_obj.content_type or "application/octet-stream",
            category=Document.CATEGORY_PROJECT,
            doc_type=Document.DOC_TYPE_SOW,
            org_id=org_id,
            context_id=str(project_id),
            uploaded_by=request.user,
            project=project,
            change_note=sow_note,
            folder_prefix=f"SOW/project/{project_id}",
        )
        uploaded.append(_doc_to_dict(doc, can_manage=True))

    return success_response(
        DocumentCodes.Success.DOCUMENT_UPLOADED_SUCCESSFULLY,
        data=uploaded,
    )


# ══════════════════════════════════════════════════════════════════════════════
# PROJECT SOW — List latest
# GET /api/v1/projects/<project_id>/documents
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="List Project SOW Documents (Latest)",
    tags=["Documents - Project SOW"],
    description=(
        "Returns latest version of each SOW document for the project.\n\n"
        "`can_manage=true` → Admin/Sales/Finance → UI shows Download & Delete buttons.\n"
        "`can_manage=false` → all other roles → view only (eye icon).\n\n"
        "All authenticated users can call this."
    ),
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_project_documents(request, project_id):
    _, org_id = _get_project_and_org(project_id)
    logger.info("list_project_documents: project=%s by=%s", project_id, request.user.id)

    raw_docs = S3DocumentService.list_documents(
        category=Document.CATEGORY_PROJECT,
        org_id=org_id,
        context_id_field="project_id",
        context_id=str(project_id),
    )
    return success_response(
        DocumentCodes.Success.DOCUMENT_LISTED_SUCCESSFULLY,
        data=_build_doc_list(raw_docs, request.user),
    )


# ══════════════════════════════════════════════════════════════════════════════
# PROJECT SOW — Version history
# GET /api/v1/projects/<project_id>/documents/versions
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Project SOW Version History",
    tags=["Documents - Project SOW"],
    description="All versions of SOW documents for a project. All authenticated users.",
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_project_document_versions(request, project_id):
    _, org_id = _get_project_and_org(project_id)
    logger.info("list_project_document_versions: project=%s by=%s", project_id, request.user.id)

    return success_response(
        DocumentCodes.Success.DOCUMENT_VERSION_LISTED,
        data=S3DocumentService.list_versions(
            category=Document.CATEGORY_PROJECT,
            org_id=org_id,
            context_id_field="project_id",
            context_id=str(project_id),
        ),
    )


# ══════════════════════════════════════════════════════════════════════════════
# SHARED — Update (new version)
# PUT /api/v1/documents/<doc_id>/update
# Works for BOTH client and project documents
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Update SOW Document (New Version)",
    tags=["Documents - Shared"],
    description=(
        "Upload a new version of any SOW document (client or project).\n"
        "Old version is preserved for audit trail.\n\n"
        "**Body:** multipart/form-data\n"
        "- `sow_file` — File (required, single file)\n"
        "- `sow_note` — Text (optional change note)\n\n"
        "**Allowed:** Admin, Sales, Finance only."
    ),
    parameters=[
        OpenApiParameter("doc_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_document(request, doc_id):
    _assert_write(request.user)

    files = _get_files(request)
    if not files:
        raise AppException(DocumentCodes.Validation.NO_FILE_PROVIDED)

    file_obj = files[0]
    if file_obj.size > MAX_FILE_SIZE:
        raise AppException(DocumentCodes.Validation.FILE_TOO_LARGE)

    logger.info("update_document: doc=%s by=%s role=%s",
                doc_id, request.user.id, _role_name(request.user))

    doc = S3DocumentService.update_document(
        document_id=doc_id,
        file_obj=file_obj,
        filename=file_obj.name,
        content_type=file_obj.content_type or "application/octet-stream",
        updated_by=request.user,
        change_note=_get_note(request),
    )
    return success_response(
        DocumentCodes.Success.DOCUMENT_UPDATED_SUCCESSFULLY,
        data=_doc_to_dict(doc, can_manage=True),
    )


# ══════════════════════════════════════════════════════════════════════════════
# SHARED — Download
# GET /api/v1/documents/<doc_id>/download
# Works for BOTH client and project documents
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Download SOW Document",
    tags=["Documents - Shared"],
    description=(
        "Generate a fresh pre-signed S3 URL for downloading any SOW document "
        "(client or project).\n\n"
        "URL expires in 3600 seconds (1 hour).\n\n"
        "**Allowed:** Admin, Sales, Finance only."
    ),
    parameters=[
        OpenApiParameter("doc_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def download_document(request, doc_id):
    _assert_write(request.user)

    logger.info("download_document: doc=%s by=%s role=%s",
                doc_id, request.user.id, _role_name(request.user))

    return success_response(
        DocumentCodes.Success.DOCUMENT_DOWNLOADED,
        data=S3DocumentService.get_download_url(doc_id),
    )


# ══════════════════════════════════════════════════════════════════════════════
# SHARED — Delete
# DELETE /api/v1/documents/<doc_id>/delete
# Works for BOTH client and project documents
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Delete SOW Document",
    tags=["Documents - Shared"],
    description=(
        "Soft-delete a SOW document (client or project) and remove it from S3.\n\n"
        "If the deleted doc was the latest version, the previous version "
        "is automatically promoted to `is_latest=True`.\n\n"
        "**Allowed:** Admin, Sales, Finance only."
    ),
    parameters=[
        OpenApiParameter("doc_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_document(request, doc_id):
    _assert_write(request.user)

    logger.info("delete_document: doc=%s by=%s role=%s",
                doc_id, request.user.id, _role_name(request.user))

    deleted_id = S3DocumentService.delete_document(doc_id, request.user)
    return success_response(
        DocumentCodes.Success.DOCUMENT_DELETED_SUCCESSFULLY,
        data={"id": deleted_id},
    )
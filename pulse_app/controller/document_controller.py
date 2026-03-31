# pulse_app/controller/document_controller.py
"""
Shared SOW document endpoints — work for BOTH client and project documents.
doc_id is globally unique so no scoping needed.

ROUTES (registered in base_controller.py):

  Client SOW — scoped:
    POST   /clients/<client_id>/documents/upload    → upload_client_document
    GET    /clients/<client_id>/documents           → list_client_documents
    GET    /clients/<client_id>/documents/versions  → list_client_document_versions

  Project SOW — scoped:
    POST   /projects/<project_id>/documents/upload    → upload_project_document
    GET    /projects/<project_id>/documents           → list_project_documents
    GET    /projects/<project_id>/documents/versions  → list_project_document_versions

  Shared (works for BOTH client and project docs):
    PUT    /documents/<doc_id>/update    → update_document   (new version)
    GET    /documents/<doc_id>/download  → download_document (secure S3 stream to disk)
    DELETE /documents/<doc_id>/delete    → delete_document   (soft-delete + S3)

─────────────────────────────────────────────────────────
SECURE DOWNLOAD — HOW IT WORKS:
─────────────────────────────────────────────────────────
  Backend  : GET /documents/<doc_id>/download
             Streams the file bytes directly from S3.
             Header: Content-Disposition: attachment; filename="..."
             → Browser MUST save to disk. Cannot open inline. No presigned URL exposed.

  Frontend (React/JS):
             const response = await axios.get(
               `/documents/${docId}/download`,
               { responseType: 'blob', headers: { Authorization: `Bearer ${token}` } }
             );
             const blob = new Blob([response.data]);
             const url  = URL.createObjectURL(blob);
             const link = document.createElement('a');
             link.href     = url;
             link.download = filename;   // filename from doc.file_name
             link.click();
             URL.revokeObjectURL(url);

  Why stream instead of presigned URL?
    - Presigned URLs can be copied and shared — bypass auth entirely.
    - Streaming through backend enforces auth on every download.
    - Content-Disposition: attachment prevents opening in browser tab.
─────────────────────────────────────────────────────────

PERMISSIONS:
  Upload / Update / Delete / Download → Admin, Sales, Finance only
  List / Version history              → all authenticated users
                                        (can_manage=False hides action buttons)

S3 STRUCTURE:
  Document/Client/<client_id>/<uuid>_<filename>
  SOW/project/<project_id>/<uuid>_<filename>

doc_type: always Document.DOC_TYPE_SOW ("SOW")
"""
import logging

import boto3
from botocore.exceptions import ClientError
from django.conf import settings
from django.http import StreamingHttpResponse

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
    """All files uploaded under the sow_file key (supports multiple)."""
    return request.FILES.getlist("sow_file")


def _get_note(request):
    return request.POST.get("sow_note") or request.POST.get("change_note") or None


def _doc_to_dict(doc: Document, can_manage: bool = True) -> dict:
    return {
        "id":           str(doc.id),
        "doc_type":     doc.doc_type,       # always "SOW"
        "file_name":    doc.file_name,
        "url":          None,               # SECURITY: never expose S3 URL — use /download endpoint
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


# ── Secure S3 streaming helper ────────────────────────────────────────────────

def _stream_from_s3(s3_key: str, filename: str, content_type: str) -> StreamingHttpResponse:
    """
    Stream file bytes directly from S3 to the client.

    WHY STREAMING INSTEAD OF PRESIGNED URL:
      - Presigned URLs bypass authentication — anyone with the URL can download.
      - Streaming through the backend enforces auth token on every request.
      - Content-Disposition: attachment forces browser to save to disk,
        NOT open inline (PDFs won't render in browser tab).

    Content-Disposition: attachment; filename="..."
      → Browser triggers "Save As" dialog / downloads to default folder.
    """
    try:
        s3_client = boto3.client(
            "s3",
            region_name=settings.AWS_S3_REGION_NAME,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        )
        s3_response = s3_client.get_object(
            Bucket=settings.AWS_STORAGE_BUCKET_NAME,
            Key=s3_key,
        )
    except ClientError as e:
        logger.error("_stream_from_s3: S3 get_object failed key=%s error=%s", s3_key, e)
        raise AppException(DocumentCodes.Error.S3_UPLOAD_FAILED)

    def _chunked_iterator(body, chunk_size=8192):
        """Yield file in chunks to avoid loading entire file into memory."""
        while True:
            chunk = body.read(chunk_size)
            if not chunk:
                break
            yield chunk

    response = StreamingHttpResponse(
        _chunked_iterator(s3_response["Body"]),
        content_type=content_type,
    )

    # attachment → browser MUST save file to disk, cannot open inline
    safe_filename = filename.replace('"', '\\"')
    response["Content-Disposition"] = f'attachment; filename="{safe_filename}"'
    response["Content-Length"]      = s3_response["ContentLength"]

    # Prevent caching of sensitive documents
    response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response["Pragma"]        = "no-cache"

    return response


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
        "- `sow_note` — Text (optional)\n\n"
        "S3 path: `Document/Client/<client_id>/<filename>`  |  doc_type: **SOW**\n\n"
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

        logger.info(
            "upload_client_document: client=%s file=%s by=%s",
            client_id, file_obj.name, request.user.id,
        )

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
        "Returns latest version of each SOW document for the client.\n"
        "Multiple uploaded files each appear as separate entries.\n"
        "`can_manage=true`  → Admin/Sales/Finance → show Download + Remove + Replace buttons.\n"
        "`can_manage=false` → all other roles     → no action buttons.\n\n"
        "All authenticated users can call this.\n"
        "url is always null — use GET /documents/<id>/download to download."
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
        "- `sow_note` — Text (optional)\n\n"
        "S3 path: `SOW/project/<project_id>/<filename>`  |  doc_type: **SOW**\n\n"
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

        logger.info(
            "upload_project_document: project=%s file=%s by=%s",
            project_id, file_obj.name, request.user.id,
        )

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
        "Returns latest version of each SOW document for the project.\n"
        "Multiple uploaded files each appear as separate entries.\n"
        "`can_manage=true`  → Admin/Sales/Finance → show Download + Remove + Replace buttons.\n"
        "`can_manage=false` → all other roles     → no action buttons.\n\n"
        "url is always null — use GET /documents/<id>/download to download."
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
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Update SOW Document (New Version)",
    tags=["Documents - Shared"],
    description=(
        "Upload a new version of any SOW document (client or project).\n"
        "Old version preserved in DB for full audit trail.\n\n"
        "**Body:** multipart/form-data\n"
        "- `sow_file`   — File (required, single file)\n"
        "- `change_note` — Text (optional)\n\n"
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

    logger.info("update_document: doc=%s by=%s", doc_id, request.user.id)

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
# SHARED — Download (secure S3 stream — NOT a presigned URL)
# GET /api/v1/documents/<doc_id>/download
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Download SOW Document (Secure Stream)",
    tags=["Documents - Shared"],
    description=(
        "Streams the document bytes directly from S3 through the backend.\n\n"
        "**Security:** No presigned URL is generated or exposed. "
        "Auth token is required on every download request.\n\n"
        "**Content-Disposition: attachment** → browser saves file to disk. "
        "PDF will NOT open in a browser tab.\n\n"
        "**Frontend usage:**\n"
        "```js\n"
        "const res = await axios.get(`/documents/${docId}/download`, {\n"
        "  responseType: 'blob',\n"
        "  headers: { Authorization: `Bearer ${token}` }\n"
        "});\n"
        "const url  = URL.createObjectURL(new Blob([res.data]));\n"
        "const link = document.createElement('a');\n"
        "link.href     = url;\n"
        "link.download = doc.file_name;\n"
        "link.click();\n"
        "URL.revokeObjectURL(url);\n"
        "```\n\n"
        "**Allowed:** Admin, Sales, Finance only."
    ),
    parameters=[
        OpenApiParameter("doc_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def download_document(request, doc_id):
    # 1. Permission check — only Admin, Sales, Finance
    _assert_write(request.user)

    # 2. Fetch document record
    doc = Document.objects.filter(id=doc_id, is_deleted=False).first()
    if not doc:
        raise AppException(DocumentCodes.NotFound.DOCUMENT_NOT_FOUND)

    logger.info(
        "download_document: doc=%s file=%s by=%s role=%s",
        doc_id, doc.file_name, request.user.id, _role_name(request.user),
    )

    # 3. Stream directly from S3 — no presigned URL generated or exposed
    return _stream_from_s3(
        s3_key=doc.s3_key,
        filename=doc.file_name,
        content_type=doc.content_type or "application/octet-stream",
    )


# ══════════════════════════════════════════════════════════════════════════════
# SHARED — Delete
# DELETE /api/v1/documents/<doc_id>/delete
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Delete SOW Document",
    tags=["Documents - Shared"],
    description=(
        "Soft-delete a SOW document and remove it from S3.\n\n"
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

    logger.info("delete_document: doc=%s by=%s", doc_id, request.user.id)

    deleted_id = S3DocumentService.delete_document(doc_id, request.user)
    return success_response(
        DocumentCodes.Success.DOCUMENT_DELETED_SUCCESSFULLY,
        data={"id": deleted_id},
    )
"""
pulse_app/controller/client_controller.py

Accepts BOTH:
  1. application/json         — client fields as JSON, no file upload
  2. multipart/form-data      — client fields as JSON string in a `data` key
                                + sow_file (File, repeatable)
                                + sow_note (Text)

multipart body example:
  data        = '{"name":"Acme", "contact_email":"a@b.com", ...}'  ← JSON string
  sow_file    = <binary>                                            ← File (repeat for multiple)
  sow_note    = "Initial SOW"                                       ← Text (optional)

JSON body example (no files):
  { "name": "Acme", "contact_email": "a@b.com", ... }

Endpoints
─────────
POST   /clients                                           → create_client
POST   /org/<org_id>/clients                              → list_clients
GET    /clients/<client_id>                               → view_client
PUT    /org/<org_id>/clients/<client_id>/users/<user_id>  → update_client
DELETE /client/<client_id>                                → delete_client

Document permissions:
  Admin, Sales, Finance  → upload / delete / download
  All other roles        → view only (can_manage=false)
"""
import json
import logging

from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.serializers.client import ClientCreateSerializer
from pulse_app.serializers.client_list_serializer import ClientListSerializer
from pulse_app.serializers.client_request_serializers import (
    ListClientsRequestSerializer,
    DeleteClientRequestSerializer,
    UpdateClientRequestSerializer,
)
from pulse_app.service.client_service import ClientService
from pulse_app.service.s3_service import S3DocumentService
from pulse_app.model.document import Document
from pulse_app.model.client import Client
from pulse_app.utils.exception_handler import (
    AppException,
    success_response,
    validation_error_response,
)
from pulse_app.constants.client_codes import ClientCodes

logger = logging.getLogger(__name__)

MAX_FILE_SIZE = 20 * 1024 * 1024       # 20 MB
_WRITE_ROLES = {"admin", "sales", "finance", "super", "delivery manager"}


# ── Helpers: mixed JSON + multipart parsing ───────────────────────────────────

def _parse_request_data(request) -> dict:
    """
    Unified data extractor that works for both:
      - application/json      → request.data is already a parsed dict
      - multipart/form-data   → client fields are in a `data` JSON string key
                                inside request.POST; files are in request.FILES

    Returns a plain dict of client fields (no files).
    """
    content_type = request.content_type or ""

    if "multipart" in content_type or "form-data" in content_type:
        raw = request.POST.get("data", "").strip()
        if not raw:
            # Fallback: fields sent as flat form keys
            return request.POST.dict()
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {}
    else:
        return request.data


# ── Permission helpers ────────────────────────────────────────────────────────

def _role_name(user) -> str:
    try:
        return (user.role.name or "").strip().lower()
    except AttributeError:
        return ""


def _can_write_doc(user) -> bool:
    return _role_name(user) in _WRITE_ROLES


# ── Document helpers ──────────────────────────────────────────────────────────

def _doc_to_dict(doc: Document, can_manage: bool) -> dict:
    return {
        "id":           str(doc.id),
        "file_name":    doc.file_name,
        "url":          doc.s3_url,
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


def _fetch_client_documents(client_id: str, org_id: str, user) -> list:
    """Return latest SOW docs for a client with can_manage flag per user role."""
    raw_docs   = S3DocumentService.list_documents(
        category=Document.CATEGORY_CLIENT,
        org_id=org_id,
        context_id_field="client_id",
        context_id=client_id,
    )
    can_manage = _can_write_doc(user)
    for doc in raw_docs:
        doc["can_manage"] = can_manage
    return raw_docs


def _upload_sow_files(request, client_obj: Client, org_id: str) -> list:
    """
    Upload every sow_file from the multipart request for this client.
    sow_note may come from a flat POST field OR from inside the `data` JSON.
    S3 path: SOW/client/<client_id>/<filename>
    Returns list of doc dicts. Empty list if no files or no permission.
    """
    files = request.FILES.getlist("sow_file")

    if not files:
        return []

    if not _can_write_doc(request.user):
        logger.warning(
            "_upload_sow_files: user=%s role=%s — no doc-write permission, skipping",
            request.user.id, _role_name(request.user),
        )
        return []

    parsed = _parse_request_data(request)
    sow_note = (
        request.POST.get("sow_note")
        or request.POST.get("change_note")
        or parsed.get("sow_note")
        or parsed.get("change_note")
        or None
    )

    uploaded = []
    for file_obj in files:
        if file_obj.size > MAX_FILE_SIZE:
            logger.warning("_upload_sow_files: %s too large (%s bytes) — skipped",
                           file_obj.name, file_obj.size)
            continue

        logger.info("_upload_sow_files: client=%s file=%s by=%s",
                    client_obj.id, file_obj.name, request.user.id)

        doc = S3DocumentService.upload_document(
            file_obj=file_obj,
            filename=file_obj.name,
            content_type=file_obj.content_type or "application/octet-stream",
            category=Document.CATEGORY_CLIENT,
            org_id=org_id,
            context_id=str(client_obj.id),
            uploaded_by=request.user,
            client=client_obj,
            change_note=sow_note,
        )
        uploaded.append(_doc_to_dict(doc, can_manage=True))

    return uploaded


def _delete_sow_docs(request, user) -> list:
    """
    Delete docs whose IDs are in:
      - delete_doc_ids flat multipart field (comma-separated string)
      - OR delete_doc_ids inside the `data` JSON string (array or string)
      - OR delete_doc_ids list in JSON body

    Only runs if user has write permission.
    Returns list of successfully deleted doc IDs.
    """
    if not _can_write_doc(user):
        return []

    # Try flat form field first
    raw = request.POST.get("delete_doc_ids", "").strip()
    if raw:
        doc_ids = [d.strip() for d in raw.split(",") if d.strip()]
    else:
        val = _parse_request_data(request).get("delete_doc_ids")
        if isinstance(val, list):
            doc_ids = [str(v).strip() for v in val if v]
        elif isinstance(val, str):
            doc_ids = [d.strip() for d in val.split(",") if d.strip()]
        else:
            doc_ids = []

    deleted = []
    for doc_id in doc_ids:
        try:
            S3DocumentService.delete_document(doc_id, user)
            deleted.append(doc_id)
            logger.info("_delete_sow_docs: doc=%s deleted by user=%s", doc_id, user.id)
        except Exception as exc:
            logger.warning("_delete_sow_docs: failed doc=%s — %s", doc_id, exc)
    return deleted


# ══════════════════════════════════════════════════════════════════════════════
# CREATE CLIENT
# POST /api/v1/clients
#
# Accepts:
#   Content-Type: application/json
#     { "name": "Acme", "contact_email": "...", ... }
#
#   Content-Type: multipart/form-data
#     data     = '{"name":"Acme", "contact_email":"...", ...}'
#     sow_file = <binary>          (repeat for multiple)
#     sow_note = "Initial SOW"     (optional)
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Create Client",
    description=(
        "Create a client. Supports **two content types**:\n\n"
        "**1. `application/json`** — client fields as a normal JSON body. "
        "No file upload in this mode.\n\n"
        "**2. `multipart/form-data`** — send client fields as a JSON string "
        "in the `data` key, and attach SOW files with the `sow_file` key "
        "(repeat the key for multiple files).\n\n"
        "**multipart body keys:**\n"
        "- `data` *(required)* — JSON string of client fields\n"
        "- `sow_file` *(optional, repeatable)* — PDF/DOC/DOCX ≤ 20 MB\n"
        "- `sow_note` *(optional)* — change note for uploaded files\n\n"
        "**JSON fields inside `data`:**\n"
        "`name`, `contact_email`, `contact_person`, `phone`, `locality`, "
        "`industry`, `region` (UUID), `managed_by` (UUID), `user_id` (UUID)\n\n"
        "Document upload is restricted to Admin / Sales / Finance roles.\n\n"
        "**Response includes `documents[]`.**"
    ),
    tags=["Client"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_client(request):
    data = _parse_request_data(request)

    serializer = ClientCreateSerializer(data=data, context={"request": request})
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    org_id = str(request.user.organization_id)
    logger.info("create_client by user=%s org=%s", request.user.id, org_id)

    client    = ClientService.create_client(serializer.validated_data, org_id)
    documents = _upload_sow_files(request, client, org_id)

    result           = dict(ClientListSerializer(client).data)
    result["score"]     = 100
    result["documents"] = documents

    return success_response(ClientCodes.Success.CLIENT_CREATED_SUCCESSFULLY, data=result)


# ══════════════════════════════════════════════════════════════════════════════
# LIST CLIENTS
# POST /api/v1/org/<org_id>/clients
# (JSON only — no files needed for listing)
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="List Clients",
    description="Paginated list of clients with optional filters.",
    request=ListClientsRequestSerializer,
    tags=["Client"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def list_clients(request, org_id):
    serializer = ListClientsRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("list_clients org=%s", org_id)

    result = ClientService.list_clients(
        org_id,
        serializer.get_filter_params(),
        serializer.validated_data["page_size"],
        serializer.validated_data["page_number"],
    )
    data = list(ClientListSerializer(result["queryset"], many=True).data)
    client_scores = result["client_scores"]

    for item in data:
        item["score"] = client_scores.get(str(item["id"]), 0.0)

    return success_response(ClientCodes.Success.CLIENT_LIST_FETCHED_SUCCESSFULLY, data={
        "total_records": result["total_records"],
        "page_size":     result["page_size"],
        "page_number":   result["page_number"],
        "total_page":    result["total_page"],
        "data":          data,
    })


# ══════════════════════════════════════════════════════════════════════════════
# VIEW CLIENT
# GET /api/v1/clients/<client_id>
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Get Client Detail",
    description=(
        "Fetch full client details including SOW documents.\n\n"
        "Each document in `documents[]` contains:\n"
        "- `id` — use as `doc_id` for delete/download\n"
        "- `file_name`, `url`, `version`, `change_note`, `created_at`\n"
        "- `can_manage` — `true` for Admin/Sales/Finance\n\n"
        "All authenticated users can call this endpoint."
    ),
    tags=["Client"],
    parameters=[
        OpenApiParameter("client_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def view_client(request, client_id):
    logger.info("view_client client_id=%s by user=%s", client_id, request.user.id)

    data = ClientService.get_client_detail(client_id)

    # Resolve org_id — service returns it if available, otherwise fetch from DB
    org_id = str(data.get("organisation_id") or "")
    if not org_id:
        client_obj = Client.objects.filter(id=client_id, is_deleted=False).first()
        if client_obj:
            org_id = str(client_obj.organization_id)

    documents = []
    if org_id:
        documents = _fetch_client_documents(str(client_id), org_id, request.user)

    if isinstance(data, dict):
        data["documents"] = documents

    return success_response(
        ClientCodes.Success.CLIENT_DETAIL_FETCHED_SUCCESSFULLY,
        data=[data],
    )


# ══════════════════════════════════════════════════════════════════════════════
# UPDATE CLIENT
# PUT /api/v1/org/<org_id>/clients/<client_id>/users/<user_id>
#
# Accepts:
#   Content-Type: application/json
#     { "name": "...", "delete_doc_ids": ["uuid1", "uuid2"], ... }
#
#   Content-Type: multipart/form-data
#     data           = '{"name":"...", "delete_doc_ids":["uuid1"], ...}'
#     sow_file       = <binary>       (repeat for multiple new uploads)
#     sow_note       = "v2 SOW"       (optional)
#     delete_doc_ids = "uuid1,uuid2"  (alternative flat form field)
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Update Client",
    description=(
        "Update client fields and manage SOW documents in one request.\n\n"
        "**Supports two content types:**\n\n"
        "**1. `application/json`** — send updated fields + `delete_doc_ids` "
        "list as a normal JSON body. No file upload.\n\n"
        "**2. `multipart/form-data`** — send client fields as a JSON string "
        "in the `data` key, with optional new file uploads and deletions.\n\n"
        "**multipart body keys:**\n"
        "- `data` — JSON string of updated client fields + optional "
        "`delete_doc_ids` array\n"
        "- `sow_file` *(optional, repeatable)* — new files to upload\n"
        "- `sow_note` *(optional)* — change note for new uploads\n"
        "- `delete_doc_ids` *(optional)* — comma-separated IDs to delete "
        "(alternative to putting them inside `data`)\n\n"
        "**Response includes `documents[]`** with all currently active docs."
    ),
    tags=["Client"],
    parameters=[
        OpenApiParameter("org_id",    OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("client_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("user_id",   OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_client(request, org_id, client_id, user_id):
    data = _parse_request_data(request)

    serializer = UpdateClientRequestSerializer(data=data, partial=True)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("update_client client_id=%s by user=%s", client_id, user_id)

    updated_client = ClientService.update_client(
        client_id, org_id, serializer.validated_data, user_id
    )

    deleted_ids    = _delete_sow_docs(request, request.user)
    newly_uploaded = _upload_sow_files(request, updated_client, str(org_id))
    all_documents  = _fetch_client_documents(str(client_id), str(org_id), request.user)

    return success_response(
        ClientCodes.Success.CLIENT_UPDATED_SUCCESSFULLY,
        data={
            "client_id":       str(updated_client.id),
            "deleted_doc_ids": deleted_ids,
            "new_documents":   newly_uploaded,
            "documents":       all_documents,
        },
    )


# ══════════════════════════════════════════════════════════════════════════════
# DELETE CLIENT
# DELETE /api/v1/client/<client_id>
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Delete Client",
    description="Soft-delete a client. Requires `user_id` in request body.",
    request=DeleteClientRequestSerializer,
    tags=["Client"],
    parameters=[
        OpenApiParameter("client_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_client(request, client_id, *args, **kwargs):
    serializer = DeleteClientRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    user_id = serializer.validated_data["user_id"]
    logger.info("delete_client client_id=%s by user=%s", client_id, user_id)
    ClientService.delete_client(client_id, user_id)
    return success_response(ClientCodes.Success.CLIENT_DELETED_SUCCESSFULLY)
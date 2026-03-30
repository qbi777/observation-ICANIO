"""
pulse_app/controller/client_controller.py

Accepts BOTH:
  1. application/json         — client fields as JSON, no file upload
  2. multipart/form-data      — client fields as JSON string in `data` key
                                + sow_file (File, repeatable)
                                + sow_note (Text)

DOCUMENT BEHAVIOUR PER ENDPOINT:
  POST   /clients                                          → create_client
         Upload SOW files in same request. Response includes documents[].

  GET    /clients/<client_id>                              → view_client
         Returns client detail + documents[] with can_manage flag.
         can_manage=true  → Admin/Sales/Finance → UI shows eye icon + Download + Delete
         can_manage=false → all other roles     → UI shows eye icon only (view/download URL)

  PUT    /org/<org_id>/clients/<client_id>/users/<user_id> → update_client
         Upload new SOW files + delete existing docs in same request.
         delete_doc_ids: comma-separated IDs (flat field) or array inside data JSON.
         Response includes updated documents[].

  DELETE /client/<client_id>                               → delete_client
         Soft-deletes the client AND deletes all its SOW documents from S3.

PERMISSIONS:
  Admin, Sales, Finance  → upload / update / download / delete docs
  All other roles        → view only (can_manage=false)

S3 PATH: SOW/client/<client_id>/<uuid>_<filename>
doc_type: always Document.DOC_TYPE_SOW ("SOW")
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
from pulse_app.constants.document_codes import DocumentCodes

logger = logging.getLogger(__name__)

MAX_FILE_SIZE = 20 * 1024 * 1024
_WRITE_ROLES  = {"admin", "sales", "finance"}


# ── Permission helpers ────────────────────────────────────────────────────────

def _role_name(user) -> str:
    try:
        return (user.role.name or "").strip().lower()
    except AttributeError:
        return ""


def _can_write_doc(user) -> bool:
    return _role_name(user) in _WRITE_ROLES


# ── Mixed content-type parsing ────────────────────────────────────────────────

def _parse_request_data(request) -> dict:
    """
    Works for both application/json and multipart/form-data.
    For multipart: client fields must be inside `data` JSON string key.
    Falls back to flat form fields if `data` key is missing.
    """
    content_type = request.content_type or ""
    if "multipart" in content_type or "form-data" in content_type:
        raw = request.POST.get("data", "").strip()
        if raw:
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                pass
        return request.POST.dict()
    return request.data


# ── Document helpers ──────────────────────────────────────────────────────────

def _doc_to_dict(doc: Document, can_manage: bool) -> dict:
    return {
        "id":           str(doc.id),
        "doc_type":     doc.doc_type,        # always "SOW"
        "file_name":    doc.file_name,
        "url":          doc.s3_url,          # pre-signed URL for eye icon / inline view
        "file_size":    doc.file_size,
        "content_type": doc.content_type,
        "version":      doc.version,
        "is_latest":    doc.is_latest,
        "change_note":  doc.change_note,
        "uploaded_by":  str(doc.uploaded_by_id) if doc.uploaded_by_id else None,
        "can_manage":   can_manage,          # true → show Download + Delete buttons
        "created_at":   doc.created_at.isoformat(),
        "updated_at":   doc.updated_at.isoformat(),
    }


def _fetch_client_documents(client_id: str, org_id: str, user) -> list:
    """
    Latest SOW docs for a client with can_manage flag set per user role.
    Used by view_client and update_client response.
    """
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
    Upload every sow_file from multipart request for this client.
    S3 path: SOW/client/<client_id>/<filename>
    doc_type: SOW always.
    Returns [] if no files or user has no write permission.
    """
    files = request.FILES.getlist("sow_file")
    if not files or not _can_write_doc(request.user):
        return []

    parsed   = _parse_request_data(request)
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
            logger.warning("_upload_sow_files: %s too large — skipped", file_obj.name)
            continue

        logger.info("_upload_sow_files: client=%s file=%s by=%s",
                    client_obj.id, file_obj.name, request.user.id)

        doc = S3DocumentService.upload_document(
            file_obj=file_obj,
            filename=file_obj.name,
            content_type=file_obj.content_type or "application/octet-stream",
            category=Document.CATEGORY_CLIENT,
            doc_type=Document.DOC_TYPE_SOW,        # always SOW
            org_id=org_id,
            context_id=str(client_obj.id),
            uploaded_by=request.user,
            client=client_obj,
            change_note=sow_note,
            folder_prefix=f"SOW/client/{client_obj.id}",
        )
        uploaded.append(_doc_to_dict(doc, can_manage=True))

    return uploaded


def _delete_sow_docs(request, user) -> list:
    """
    Delete docs whose IDs come from:
      - delete_doc_ids flat POST field (comma-separated string)
      - OR delete_doc_ids inside the `data` JSON (list or string)
      - OR delete_doc_ids in JSON body (list)
    Only runs when user has write permission.
    """
    if not _can_write_doc(user):
        return []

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


def _delete_all_client_docs(client_id: str, org_id: str, user):
    """
    Hard-delete ALL SOW documents for a client from S3 + soft-delete DB records.
    Called when the client itself is deleted.
    """
    docs = Document.objects.filter(
        category=Document.CATEGORY_CLIENT,
        org_id=org_id,
        client_id=client_id,
        is_deleted=False,
    )
    for doc in docs:
        try:
            S3DocumentService.delete_document(str(doc.id), user)
            logger.info("_delete_all_client_docs: deleted doc=%s for client=%s", doc.id, client_id)
        except Exception as exc:
            logger.warning("_delete_all_client_docs: failed doc=%s — %s", doc.id, exc)


# ══════════════════════════════════════════════════════════════════════════════
# CREATE CLIENT
# POST /api/v1/clients
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Create Client",
    description=(
        "Create a client. Supports **two content types**:\n\n"
        "**1. `application/json`** — client fields as JSON. No file upload.\n\n"
        "**2. `multipart/form-data`** — send client fields as a JSON string "
        "in the `data` key, attach SOW files with the `sow_file` key "
        "(repeat for multiple).\n\n"
        "**multipart keys:**\n"
        "- `data` *(required)* — JSON string with all client fields\n"
        "- `sow_file` *(optional, repeatable)* — PDF/DOC/DOCX ≤ 20 MB\n"
        "- `sow_note` *(optional)* — change note\n\n"
        "**Client fields inside `data`:**\n"
        "`name`, `contact_email`, `contact_person`, `phone`, `locality`, "
        "`industry`, `region` (UUID), `managed_by` (UUID), `user_id` (UUID)\n\n"
        "Doc upload: Admin/Sales/Finance only.\n"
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

    result              = dict(ClientListSerializer(client).data)
    result["score"]     = 100
    result["documents"] = documents

    return success_response(ClientCodes.Success.CLIENT_CREATED_SUCCESSFULLY, data=result)


# ══════════════════════════════════════════════════════════════════════════════
# LIST CLIENTS
# POST /api/v1/org/<org_id>/clients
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
    for item in data:
        item["score"] = 100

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
        "**`documents[]` fields:**\n"
        "- `id` — use as `doc_id` for download/delete\n"
        "- `doc_type` — always `SOW`\n"
        "- `file_name`, `url` (pre-signed, for eye icon), `version`, "
        "`change_note`, `created_at`\n"
        "- `can_manage`:\n"
        "  - `true` → Admin/Sales/Finance → show **eye icon + Download + Delete** buttons\n"
        "  - `false` → all other roles → show **eye icon only** (open `url` in browser)\n\n"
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

    # Resolve org_id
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
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Update Client",
    description=(
        "Update client fields and manage SOW documents in **one request**.\n\n"
        "**Content-Type: `application/json`**\n"
        "```json\n"
        "{\n"
        '  "name": "Updated Name",\n'
        '  "delete_doc_ids": ["uuid1", "uuid2"]\n'
        "}\n"
        "```\n\n"
        "**Content-Type: `multipart/form-data`**\n"
        "- `data` — JSON string with updated client fields + optional `delete_doc_ids` array\n"
        "- `sow_file` *(repeatable)* — new files to upload\n"
        "- `sow_note` *(optional)* — change note\n"
        "- `delete_doc_ids` *(optional)* — comma-separated doc IDs to delete "
        "(alternative to putting inside `data`)\n\n"
        "**Response includes `documents[]`** — full current list after update.\n\n"
        "Doc actions: Admin/Sales/Finance only."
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

    # Delete docs marked for removal (same request)
    deleted_ids = _delete_sow_docs(request, request.user)

    # Upload new SOW files (same request)
    newly_uploaded = _upload_sow_files(request, updated_client, str(org_id))

    # Return full current document list
    all_documents = _fetch_client_documents(str(client_id), str(org_id), request.user)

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
# Also deletes all SOW documents for this client from S3.
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Delete Client",
    description=(
        "Soft-delete a client and **permanently delete all its SOW documents** from S3.\n\n"
        "Requires `user_id` in the request body.\n\n"
        "Doc deletion: all roles allowed here (cascades with client delete). "
        "The client delete itself is unrestricted by role."
    ),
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

    # Resolve org_id before deleting client record
    client_obj = Client.objects.filter(id=client_id, is_deleted=False).first()
    if client_obj:
        org_id = str(client_obj.organization_id)
        # Delete all SOW docs from S3 + soft-delete DB records
        _delete_all_client_docs(str(client_id), org_id, request.user)

    ClientService.delete_client(client_id, user_id)
    return success_response(ClientCodes.Success.CLIENT_DELETED_SUCCESSFULLY)
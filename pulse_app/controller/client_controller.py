"""
pulse_app/controller/client_controller.py

FILE SIZE VALIDATION:
  Max: 20 MB per file.
  If a file exceeds 20 MB:
    - That file is rejected with a clear error message.
    - Other valid files in the same request ARE still uploaded.
    - Response includes rejected_files[] so frontend can show per-file errors.

  Example response when one file is too large:
  {
    "success": true,
    "data": {
      "client_id": "...",
      "documents": [...],          ← successfully uploaded docs
      "rejected_files": [          ← files that failed
        {
          "filename": "big_file.pdf",
          "size_mb": 45.3,
          "error": "File 'big_file.pdf' is 45.30 MB — exceeds the 20 MB limit.",
          "code": "DOC-VAL-004"
        }
      ]
    }
  }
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
from pulse_app.model.document import Document
from pulse_app.model.client import Client
from pulse_app.utils.exception_handler import (
    AppException,
    success_response,
    validation_error_response,
)
from pulse_app.utils.document_upload_helper import (
    upload_sow_files_from_request,
    delete_sow_docs_from_request,
    fetch_documents_for_response,
)
from pulse_app.constants.client_codes import ClientCodes
from pulse_app.constants.document_codes import DocumentCodes
from pulse_app.service.s3_service import S3DocumentService

logger = logging.getLogger(__name__)


# ── Mixed content-type parsing ────────────────────────────────────────────────

def _parse_request_data(request) -> dict:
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


# ── Delete all docs for a client (cascade on client delete) ──────────────────

def _delete_all_client_docs(client_id: str, org_id: str, user):
    docs = Document.objects.filter(
        category=Document.CATEGORY_CLIENT,
        org_id=org_id,
        client_id=client_id,
        is_deleted=False,
    )
    count = 0
    for doc in docs:
        try:
            S3DocumentService.delete_document(str(doc.id), user)
            count += 1
        except Exception as exc:
            logger.warning("_delete_all_client_docs: failed doc=%s — %s", doc.id, exc)
    logger.info("_delete_all_client_docs: deleted %s docs for client=%s", count, client_id)


# ══════════════════════════════════════════════════════════════════════════════
# CREATE CLIENT
# POST /api/v1/clients
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Create Client",
    description=(
        "Create a client with optional SOW document upload.\n\n"
        "**Content-Type: multipart/form-data**\n"
        "- `data` — JSON string with all client fields\n"
        "- `sow_file` — File, repeat for multiple (PDF/DOC/DOCX)\n"
        "- `sow_note` — Text (optional)\n\n"
        "**File size limit: 20 MB per file.**\n"
        "Files over 20 MB are rejected — other valid files still upload.\n"
        "Check `rejected_files[]` in response for per-file errors.\n\n"
        "**Content-Type: application/json** — client fields only, no file upload."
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

    client = ClientService.create_client(serializer.validated_data, org_id)

    # Upload SOW files — per-file size validation inside helper
    uploaded, rejected = upload_sow_files_from_request(
        request=request,
        owner_obj=client,
        org_id=org_id,
        category=Document.CATEGORY_CLIENT,
        folder_prefix=f"SOW/client/{client.id}",
    )

    if rejected:
        logger.warning(
            "create_client: %s files rejected for client=%s: %s",
            len(rejected), client.id,
            [r["filename"] for r in rejected],
        )

    result = dict(ClientListSerializer(client).data)
    result["score"]          = 100
    result["documents"]      = uploaded
    result["rejected_files"] = rejected   # [] if all files OK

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
        "`can_manage=true` → Admin/Sales/Finance → show Download, Remove, Replace.\n"
        "`can_manage=false` → other roles → View only."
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

    org_id = str(data.get("organisation_id") or "")
    if not org_id:
        client_obj = Client.objects.filter(id=client_id, is_deleted=False).first()
        if client_obj:
            org_id = str(client_obj.organization_id)

    documents = []
    if org_id:
        documents = fetch_documents_for_response(
            context_id=str(client_id),
            org_id=org_id,
            category=Document.CATEGORY_CLIENT,
            context_id_field="client_id",
            user=request.user,
        )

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
        "Update client fields and manage SOW documents in one request.\n\n"
        "**multipart/form-data keys:**\n"
        "- `data` — JSON string with updated fields\n"
        "- `sow_file` — new File(s) to upload (repeat for multiple)\n"
        "- `sow_note` — change note for new uploads\n"
        "- `delete_doc_ids` — comma-separated IDs to delete\n\n"
        "**File size limit: 20 MB per file.**\n"
        "Files over 20 MB are rejected — others still upload.\n"
        "Check `rejected_files[]` in response for per-file errors.\n\n"
        "Response includes `documents[]` — full current list after update."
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

    # 1. Update client fields
    updated_client = ClientService.update_client(
        client_id, org_id, serializer.validated_data, user_id
    )

    # 2. Delete docs marked for removal
    deleted_ids = delete_sow_docs_from_request(request, request.user)
    if deleted_ids:
        logger.info("update_client: removed doc_ids=%s for client=%s", deleted_ids, client_id)

    # 3. Upload new files with per-file size validation
    newly_uploaded, rejected = upload_sow_files_from_request(
        request=request,
        owner_obj=updated_client,
        org_id=str(org_id),
        category=Document.CATEGORY_CLIENT,
        folder_prefix=f"SOW/client/{client_id}",
    )

    if rejected:
        logger.warning(
            "update_client: %s files rejected for client=%s: %s",
            len(rejected), client_id,
            [r["filename"] for r in rejected],
        )

    # 4. Full current document list
    all_documents = fetch_documents_for_response(
        context_id=str(client_id),
        org_id=str(org_id),
        category=Document.CATEGORY_CLIENT,
        context_id_field="client_id",
        user=request.user,
    )

    return success_response(
        ClientCodes.Success.CLIENT_UPDATED_SUCCESSFULLY,
        data={
            "client_id":       str(updated_client.id),
            "deleted_doc_ids": deleted_ids,
            "new_documents":   newly_uploaded,
            "documents":       all_documents,
            "rejected_files":  rejected,   # [] if all files OK
        },
    )


# ══════════════════════════════════════════════════════════════════════════════
# DELETE CLIENT
# DELETE /api/v1/client/<client_id>
# Cascades — deletes ALL SOW docs from S3
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Delete Client",
    description=(
        "Soft-delete a client and permanently delete all its SOW documents from S3.\n\n"
        "Order: 1) Delete all S3 files → 2) Soft-delete doc DB records → 3) Soft-delete client."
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

    client_obj = Client.objects.filter(id=client_id, is_deleted=False).first()
    if client_obj:
        _delete_all_client_docs(str(client_id), str(client_obj.organization_id), request.user)

    ClientService.delete_client(client_id, user_id)
    return success_response(ClientCodes.Success.CLIENT_DELETED_SUCCESSFULLY)
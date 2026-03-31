# pulse_app/controller/client_controller.py

"""
─────────────────────────────────────────────
WHAT EACH PAGE NEEDS FROM THE BACKEND
─────────────────────────────────────────────

CREATE PAGE  (POST /clients)
  multipart/form-data:
    data        = JSON string of client fields
    sow_file    = File  (repeat key for multiple files)
    sow_note    = Text  (optional, applies to all uploaded files)
  → Creates client + uploads ALL sow_file entries to S3
  → S3 path: Document/Client/<client_id>/<uuid>_<filename>
  → Response includes documents[] with id, file_name, url=null, can_manage

EDIT PAGE  (PUT /org/<org_id>/clients/<client_id>/users/<user_id>)
  Shows existing docs. Each doc has:
    • "Remove" button  → pass doc id in delete_doc_ids
    • "Replace Document" button → pass new file in sow_file
                                   + old doc id in delete_doc_ids
  multipart/form-data:
    data           = JSON string of updated client fields
    sow_file       = File (repeat for multiple new uploads)
    sow_note       = Text (optional)
    delete_doc_ids = "uuid1,uuid2" (comma-separated, flat field)
                     OR inside data JSON as array
  → Deletes marked docs from S3 + uploads new files
  → Response includes updated documents[]

VIEW PAGE  (GET /clients/<client_id>)
  Shows all docs (multiple files supported). Each doc has:
    • "Download" button → calls GET /documents/<doc_id>/download
                          Backend streams file bytes directly from S3.
                          Frontend uses responseType: 'blob' to trigger save-to-disk.
                          File will NOT open in browser tab.
  → Response includes documents[] with can_manage flag
  → url is always null — never expose S3 URL

DELETE CLIENT  (DELETE /client/<client_id>)
  → Hard-deletes ALL SOW documents from S3
  → Soft-deletes all document DB records
  → Soft-deletes client record
  → S3 failures are logged but never block the client soft-delete

─────────────────────────────────────────────
SECURE DOWNLOAD:
  GET /documents/<doc_id>/download
  Backend streams file bytes from S3 with:
    Content-Disposition: attachment; filename="..."
  Frontend:
    const res = await axios.get(`/documents/${docId}/download`, {
      responseType: 'blob',
      headers: { Authorization: `Bearer ${token}` }
    });
    const url  = URL.createObjectURL(new Blob([res.data]));
    const link = document.createElement('a');
    link.href     = url;
    link.download = doc.file_name;
    link.click();
    URL.revokeObjectURL(url);

─────────────────────────────────────────────
PERMISSIONS:
  Admin / Sales / Finance → upload, remove, replace, download
  All other roles         → no action buttons (can_manage=False)

S3 FOLDER: Document/Client/<client_id>/<uuid>_<filename>
doc_type : always "SOW"
"""
import json
import logging
from uuid import UUID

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

MAX_FILE_SIZE = 20 * 1024 * 1024        # 20 MB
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
    For multipart: all client fields must be inside `data` JSON string key.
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


# ── Document serialization ────────────────────────────────────────────────────

def _doc_to_dict(doc: Document, can_manage: bool) -> dict:
    """
    Serialize a Document for the response.
    url is always None — use GET /documents/<id>/download to access the file.
    can_manage=True  → Admin/Sales/Finance → UI shows Download + Remove + Replace
    can_manage=False → all other roles     → no action buttons
    """
    return {
        "id":           str(doc.id),
        "doc_type":     doc.doc_type,
        "file_name":    doc.file_name,
        "url":          None,           # SECURITY: never expose S3 URL directly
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
    """
    Fetch all latest SOW docs for a client with can_manage flag set per role.
    Multiple uploaded files each appear as separate entries.
    Used by view_client and update_client responses.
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


# ── SOW upload helper ─────────────────────────────────────────────────────────

def _upload_sow_files(request, client_obj: Client, org_id: str) -> list:
    """
    Upload all files sent under the sow_file key.
    Supports multiple files (repeat the key in form-data).
    S3 path: Document/Client/<client_id>/<uuid>_<filename>
    doc_type: always SOW.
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
            logger.warning(
                "_upload_sow_files: %s exceeds %s MB — skipped",
                file_obj.name, MAX_FILE_SIZE // 1024 // 1024,
            )
            continue

        logger.info(
            "_upload_sow_files: client=%s file=%s by=%s role=%s",
            client_obj.id, file_obj.name, request.user.id, _role_name(request.user),
        )

        doc = S3DocumentService.upload_document(
            file_obj=file_obj,
            filename=file_obj.name,
            content_type=file_obj.content_type or "application/octet-stream",
            category=Document.CATEGORY_CLIENT,
            doc_type=Document.DOC_TYPE_SOW,
            org_id=org_id,
            context_id=str(client_obj.id),
            uploaded_by=request.user,
            client=client_obj,
            change_note=sow_note,
        )
        uploaded.append(_doc_to_dict(doc, can_manage=True))

    return uploaded


# ── SOW delete helpers ────────────────────────────────────────────────────────

def _delete_sow_docs_from_request(request, user) -> list:
    """
    Delete docs whose IDs come from:
      1. Flat POST field: delete_doc_ids = "uuid1,uuid2"
      2. Inside data JSON: { "delete_doc_ids": ["uuid1", "uuid2"] }
      3. JSON body: { "delete_doc_ids": ["uuid1"] }

    Called from update_client (Remove button / Replace flow).
    Only runs when user has write permission.
    Returns list of deleted IDs.
    """
    if not _can_write_doc(user):
        return []

    # 1. Flat POST field (most reliable from multipart)
    raw = request.POST.get("delete_doc_ids", "").strip()
    if raw:
        doc_ids = [d.strip() for d in raw.split(",") if d.strip()]
    else:
        # 2 & 3. JSON body or data field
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
            logger.info(
                "_delete_sow_docs_from_request: doc=%s deleted by user=%s",
                doc_id, user.id,
            )
        except Exception as exc:
            logger.warning(
                "_delete_sow_docs_from_request: failed doc=%s — %s",
                doc_id, exc,
            )
    return deleted


def _delete_all_client_docs(client_id: str, org_id: str, user):
    """
    Delete ALL SOW docs for a client from S3 + soft-delete DB records.
    Called during client delete (cascade).

    - Filters only by client_id — most reliable FK, no UUID mismatch risk.
    - Each doc deleted independently — one S3 failure never blocks others.
    - Never raises — client soft-delete must always proceed even if S3 fails.
    - If S3 delete fails, DB record is still force-soft-deleted so nothing
      is left orphaned in the DB.
    """
    try:
        client_uuid = UUID(str(client_id))
    except (ValueError, AttributeError) as e:
        logger.error(
            "_delete_all_client_docs: invalid client UUID=%s — %s", client_id, e
        )
        return

    docs = Document.objects.filter(
        client_id=client_uuid,
        is_deleted=False,
    )

    count      = 0
    failed_ids = []

    for doc in docs:
        try:
            S3DocumentService.delete_document(str(doc.id), user)
            count += 1
        except Exception as exc:
            failed_ids.append(str(doc.id))
            logger.warning(
                "_delete_all_client_docs: S3 delete failed doc=%s — %s", doc.id, exc
            )
            # Force soft-delete the DB record even when S3 fails
            # so the client record is always cleanable
            try:
                doc.is_deleted = True
                doc.is_latest  = False
                doc.updated_by = user
                doc.save(update_fields=["is_deleted", "is_latest", "updated_by", "updated_at"])
            except Exception as db_exc:
                logger.error(
                    "_delete_all_client_docs: DB soft-delete also failed doc=%s — %s",
                    doc.id, db_exc,
                )

    logger.info(
        "_delete_all_client_docs: deleted=%s failed=%s for client=%s",
        count, len(failed_ids), client_id,
    )


# ══════════════════════════════════════════════════════════════════════════════
# CREATE CLIENT
# POST /api/v1/clients
# Content-Type: multipart/form-data
#
# POSTMAN SETUP:
#   Method  : POST
#   URL     : http://localhost:8000/api/v1/clients
#   Auth    : Bearer <token>
#   Body    : form-data
#     data      Text  '{"name":"Acme","contact_email":"a@b.com","contact_person":"John",
#                       "phone":"9999","locality":"Chennai","industry":"IT",
#                       "region":"<uuid>","managed_by":"<uuid>","user_id":"<uuid>"}'
#     sow_file  File  [select file 1]   ← add same key again for more files
#     sow_file  File  [select file 2]
#     sow_note  Text  "Initial SOW upload"
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Create Client",
    description=(
        "Create a client with optional SOW document upload in the **same request**.\n\n"
        "**Content-Type: multipart/form-data**\n"
        "- `data` — JSON string with all client fields (required)\n"
        "- `sow_file` — File, repeat key for multiple files (PDF/DOC/DOCX ≤ 20 MB)\n"
        "- `sow_note` — Text, optional change note\n\n"
        "**Content-Type: application/json** — client fields only, no file upload.\n\n"
        "S3 path: `Document/Client/<client_id>/<filename>`\n"
        "Doc upload: Admin / Sales / Finance only.\n\n"
        "Response includes `documents[]`. url is always null."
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
        "Fetch full client details including all SOW documents.\n\n"
        "**`documents[]` response fields:**\n"
        "- `id`         — doc_id, use for download/delete calls\n"
        "- `doc_type`   — always `SOW`\n"
        "- `file_name`  — original filename (use as download filename in frontend)\n"
        "- `url`        — always `null` — files not directly accessible\n"
        "- `can_manage` — `true` = Admin/Sales/Finance = show Download + Remove + Replace\n\n"
        "**Multiple docs:** all uploaded files appear as separate entries in documents[].\n\n"
        "**Secure download flow:**\n"
        "Call `GET /documents/<doc_id>/download` with Authorization header.\n"
        "Backend streams bytes with `Content-Disposition: attachment` → "
        "file saves to disk, PDF does NOT open in browser tab."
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

    # Resolve org_id from response data or fallback to DB lookup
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
        "**multipart/form-data keys:**\n"
        "- `data`           — JSON string with updated client fields\n"
        "- `sow_file`       — new File to upload (repeat for multiple)\n"
        "- `sow_note`       — change note for new uploads\n"
        "- `delete_doc_ids` — comma-separated doc IDs to delete\n\n"
        "**Remove flow:** send `delete_doc_ids=<doc_id>` only.\n"
        "**Replace flow:** send `delete_doc_ids=<old_id>` + `sow_file=<new_file>` "
        "→ old deleted, new uploaded atomically.\n"
        "**Add more docs:** send `sow_file=<file>` without delete_doc_ids.\n\n"
        "**Response includes `documents[]`** — full current list after update.\n\n"
        "Doc actions: Admin / Sales / Finance only."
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

    # 2. Delete docs marked for removal (Remove or Replace old doc)
    deleted_ids = _delete_sow_docs_from_request(request, request.user)
    if deleted_ids:
        logger.info("update_client: removed doc_ids=%s for client=%s", deleted_ids, client_id)

    # 3. Upload new files (Replace new doc or Add more docs)
    newly_uploaded = _upload_sow_files(request, updated_client, str(org_id))
    if newly_uploaded:
        logger.info(
            "update_client: uploaded %s new doc(s) for client=%s",
            len(newly_uploaded), client_id,
        )

    # 4. Return full current document list after all operations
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
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Delete Client",
    description=(
        "Soft-delete a client and **permanently delete all its SOW documents from S3**.\n\n"
        "Requires `user_id` in the request body.\n\n"
        "Order of operations:\n"
        "1. Hard-delete all SOW documents from S3\n"
        "2. Soft-delete all document DB records\n"
        "3. Soft-delete client record\n\n"
        "S3 failures are logged but never block the client soft-delete."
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
    logger.info("delete_client: client=%s by user=%s", client_id, user_id)

    # Step 1 — verify client exists
    client_obj = Client.objects.filter(id=client_id, is_deleted=False).first()
    if not client_obj:
        raise AppException(ClientCodes.NotFound.CLIENT_NOT_FOUND)

    org_id = str(client_obj.organization_id)

    # Step 2 — cascade delete all docs (S3 hard-delete + DB soft-delete)
    # Never raises — client soft-delete always proceeds even if S3 fails
    _delete_all_client_docs(str(client_id), org_id, request.user)

    # Step 3 — soft-delete the client record
    ClientService.delete_client(client_id, user_id)

    logger.info("delete_client: client=%s soft-deleted successfully", client_id)
    return success_response(ClientCodes.Success.CLIENT_DELETED_SUCCESSFULLY)
# pulse_app/utils/document_upload_helper.py
"""
Shared SOW upload helper used by both client_controller and project_controller.

BEHAVIOUR:
  - Each file is checked against MAX_FILE_SIZE (20 MB) BEFORE uploading.
  - If ANY file exceeds 20 MB:
      → That specific file is rejected with a clear error message.
      → Other valid files in the same request ARE still uploaded.
      → Response includes:
          uploaded:  [ list of successfully uploaded doc dicts ]
          rejected:  [ { filename, size_mb, error } for each oversized file ]
  - If a file upload to S3 fails (network/AWS error), it is also added
    to the rejected list with the S3 error.

SECURE DOWNLOAD:
  - url field is NOT included in list responses
  - Download only happens via GET /documents/<doc_id>/download
    which streams bytes through Django — S3 URL never exposed
"""

import logging

from pulse_app.model.document import Document
from pulse_app.service.s3_service import S3DocumentService
from pulse_app.utils.exception_handler import AppException
from pulse_app.constants.document_codes import DocumentCodes

logger = logging.getLogger(__name__)

MAX_FILE_SIZE     = 20 * 1024 * 1024
MAX_FILE_SIZE_MB  = 20
_WRITE_ROLES      = {"admin", "sales", "finance"}


def _role_name(user) -> str:
    try:
        return (user.role.name or "").strip().lower()
    except AttributeError:
        return ""


def _can_write_doc(user) -> bool:
    return _role_name(user) in _WRITE_ROLES


def _doc_to_dict(doc: Document, can_manage: bool = True) -> dict:
    """
    Serialize document for response.
    NOTE: url is intentionally excluded — download must go through
    GET /documents/<doc_id>/download which requires JWT auth.
    """
    return {
        "id":           str(doc.id),
        "doc_type":     doc.doc_type,
        "file_name":    doc.file_name,
        # url is NOT included — prevents direct S3 access from browser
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


def _mb(size_bytes: int) -> str:
    return f"{size_bytes / 1024 / 1024:.2f} MB"


def upload_sow_files_from_request(
    request,
    owner_obj,
    org_id: str,
    category: str,
    folder_prefix: str = None,   # accepted but ignored — s3_service builds path internally
) -> tuple[list, list]:
    """
    Upload all sow_file entries from the multipart request.

    Returns:
        (uploaded, rejected)
        uploaded : list of doc dicts (no url field — download via /download endpoint)
        rejected : list of { filename, size, size_mb, error } for failed files
    """
    files = request.FILES.getlist("sow_file")

    if not files:
        return [], []

    if not _can_write_doc(request.user):
        logger.warning(
            "upload_sow_files_from_request: user=%s role=%s — no permission, skipping",
            request.user.id, _role_name(request.user),
        )
        return [], []

    sow_note = (
        request.POST.get("sow_note")
        or request.POST.get("change_note")
        or None
    )

    is_project = category == Document.CATEGORY_PROJECT
    project    = owner_obj if is_project else None
    client     = owner_obj if not is_project else None

    uploaded = []
    rejected = []

    for file_obj in files:
        filename = file_obj.name
        size     = file_obj.size

        # ── Size validation ───────────────────────────────────────────────────
        if size > MAX_FILE_SIZE:
            error_msg = (
                f"File '{filename}' is {_mb(size)} — "
                f"exceeds the {MAX_FILE_SIZE_MB} MB limit. "
                f"Please compress or split the file and try again."
            )
            logger.warning(
                "upload_sow_files_from_request: %s size=%s exceeds limit — rejected",
                filename, size,
            )
            rejected.append({
                "filename": filename,
                "size":     size,
                "size_mb":  round(size / 1024 / 1024, 2),
                "error":    error_msg,
                "code":     DocumentCodes.Validation.FILE_TOO_LARGE,
            })
            continue

        # ── Upload to S3 ──────────────────────────────────────────────────────
        try:
            logger.info(
                "upload_sow_files_from_request: uploading %s (%s) for %s=%s by user=%s",
                filename, _mb(size),
                "project" if is_project else "client",
                owner_obj.id,
                request.user.id,
            )

            # NOTE: folder_prefix is NOT passed — s3_service.upload_document
            # builds the S3 path internally from category + context_id.
            # Passing folder_prefix caused TypeError in earlier versions.
            doc = S3DocumentService.upload_document(
                file_obj=file_obj,
                filename=filename,
                content_type=file_obj.content_type or "application/octet-stream",
                category=category,
                doc_type=Document.DOC_TYPE_SOW,
                org_id=org_id,
                context_id=str(owner_obj.id),
                uploaded_by=request.user,
                project=project,
                client=client,
                change_note=sow_note,
            )
            uploaded.append(_doc_to_dict(doc, can_manage=True))

        except AppException as e:
            logger.error(
                "upload_sow_files_from_request: S3 upload failed for %s — %s",
                filename, e,
            )
            rejected.append({
                "filename": filename,
                "size":     size,
                "size_mb":  round(size / 1024 / 1024, 2),
                "error":    f"Upload failed for '{filename}'. Please try again.",
                "code":     DocumentCodes.Error.S3_UPLOAD_FAILED,
            })

        except Exception as e:
            logger.exception(
                "upload_sow_files_from_request: unexpected error for %s — %s",
                filename, e,
            )
            rejected.append({
                "filename": filename,
                "size":     size,
                "size_mb":  round(size / 1024 / 1024, 2),
                "error":    f"Unexpected error uploading '{filename}'. Please try again.",
                "code":     DocumentCodes.Error.S3_UPLOAD_FAILED,
            })

    if rejected:
        logger.warning(
            "upload_sow_files_from_request: %s uploaded, %s rejected",
            len(uploaded), len(rejected),
        )

    return uploaded, rejected


def delete_sow_docs_from_request(request, user) -> list:
    """
    Delete docs whose IDs come from delete_doc_ids field.
    Supports:
      1. Flat POST field: delete_doc_ids = "uuid1,uuid2"
      2. Inside data JSON: { "delete_doc_ids": ["uuid1"] }

    Only runs when user has write permission.
    Returns list of successfully deleted IDs.
    """
    import json as _json

    if not _can_write_doc(user):
        return []

    # 1. Flat form field (most reliable from multipart)
    raw = request.POST.get("delete_doc_ids", "").strip()
    if raw:
        doc_ids = [d.strip() for d in raw.split(",") if d.strip()]
    else:
        # 2. Try parsed JSON body or data field
        content_type = request.content_type or ""
        if "multipart" in content_type or "form-data" in content_type:
            data_raw = request.POST.get("data", "").strip()
            try:
                data = _json.loads(data_raw) if data_raw else {}
            except _json.JSONDecodeError:
                data = {}
        else:
            data = request.data if hasattr(request, "data") else {}

        val = data.get("delete_doc_ids")
        if isinstance(val, list):
            doc_ids = [str(v).strip() for v in val if v]
        elif isinstance(val, str):
            doc_ids = [d.strip() for d in val.split(",") if d.strip()]
        else:
            doc_ids = []

    if not doc_ids:
        logger.debug("delete_sow_docs_from_request: no doc_ids found in request")
        return []

    deleted = []
    for doc_id in doc_ids:
        try:
            S3DocumentService.delete_document(doc_id, user)
            deleted.append(doc_id)
            logger.info(
                "delete_sow_docs_from_request: doc=%s deleted by user=%s",
                doc_id, user.id,
            )
        except Exception as exc:
            logger.warning(
                "delete_sow_docs_from_request: failed to delete doc=%s — %s",
                doc_id, exc,
            )

    return deleted


def fetch_documents_for_response(
    context_id: str,
    org_id: str,
    category: str,
    context_id_field: str,
    user,
) -> list:
    """
    Fetch latest SOW docs with can_manage flag.
    NOTE: url field is excluded from each doc — download goes through
    GET /documents/<doc_id>/download (JWT protected, streams through Django).
    """
    raw_docs   = S3DocumentService.list_documents(
        category=category,
        org_id=org_id,
        context_id_field=context_id_field,
        context_id=context_id,
    )
    can_manage = _can_write_doc(user)
    result     = []
    for doc in raw_docs:
        # Remove url — prevent direct S3 access
        doc.pop("url", None)
        doc.pop("s3_key", None)
        doc["can_manage"] = can_manage
        result.append(doc)
    return result
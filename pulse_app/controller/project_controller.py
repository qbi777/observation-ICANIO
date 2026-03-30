"""
pulse_app/controller/project_controller.py

Accepts BOTH:
  1. application/json         — project fields as JSON, no file upload
  2. multipart/form-data      — project fields as JSON string in a `data` key
                                + sow_file (File, repeatable)
                                + sow_note (Text)

This lets the frontend send everything in one request regardless of whether
files are attached.

multipart body example:
  data        = '{"project_name":"...", "resources":[...], ...}'   ← JSON string
  sow_file    = <binary>                                            ← File (repeat for multiple)
  sow_note    = "Initial SOW"                                       ← Text (optional)

JSON body example (no files):
  { "project_name": "...", "resources": [...], ... }

Endpoints
─────────
POST   /org/<org_id>/clients/<client_id>/users/<user_id>/projects
GET    /org/<org_id>/projects/<project_id>
PUT    /org/<org_id>/clients/<client_id>/users/<user_id>/projects/<project_id>
DELETE /org/<org_id>/clients/<client_id>/users/<user_id>/project/<project_id>

Document permissions:
  Admin, Sales, Finance  → upload / delete / download
  All other roles        → view only (can_manage=false)
"""
import json
import logging
from datetime import datetime

from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser

from pulse_app.constants.project import ProjectCodes, TechCodes, PECodes, DevOpsCodes
from pulse_app.constants.project.project_codes import ProjectCodes
from pulse_app.constants.document_codes import DocumentCodes

from pulse_app.utils.exception_handler import (
    AppException,
    success_response,
    validation_error_response,
)

from pulse_app.model import Project
from pulse_app.model.document import Document
from pulse_app.model.user import User

from pulse_app.serializers.project_create_serializer import ProjectCreateSerializer
from pulse_app.serializers.project_detail_serializer import ProjectDetailSerializer
from pulse_app.serializers.project_update_serializer import ProjectUpdateSerializer
from pulse_app.serializers.project_request_serializers import ListProjectsHubRequestSerializer
from pulse_app.serializers.project_reviewer_serializer import ProjectReviewerSerializer

from pulse_app.service.project_service import (
    ProjectService,
    ReviewerService,
    ConsolidationService,
)
from pulse_app.service.dropdown_service import (
    get_project_dropdown_service,
    get_org_project_dropdown_service,
)
from pulse_app.service.resource_allocation_service import ResourceAllocationService
from pulse_app.service.s3_service import S3DocumentService

from pulse_app.utils.review_cycle_validator import validate_review_period

logger = logging.getLogger(__name__)

MAX_FILE_SIZE = 20 * 1024 * 1024       # 20 MB
_WRITE_ROLES  = {"admin", "sales", "finance"}


# ── Helpers: mixed JSON + multipart parsing ───────────────────────────────────

def _parse_request_data(request) -> dict:
    """
    Unified data extractor that works for both:
      - application/json  → request.data is already a parsed dict
      - multipart/form-data → project fields are in a `data` JSON string key
                              inside request.POST; files are in request.FILES

    Returns a plain dict of project fields (no files).
    """
    content_type = request.content_type or ""

    if "multipart" in content_type or "form-data" in content_type:
        raw = request.POST.get("data", "").strip()
        if not raw:
            # Fallback: maybe fields were sent as flat form keys (not JSON string)
            return request.POST.dict()
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {}
    else:
        # JSON body — request.data is already parsed by DRF
        return request.data


def _parse_json_field(request, field_name: str):
    """
    For a field that may arrive either:
      - as a native Python value (already parsed from JSON body)
      - as a JSON string inside a multipart form field
    Returns the parsed Python value, or None if missing/invalid.
    """
    value = _parse_request_data(request).get(field_name)
    if value is None:
        return None
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return None
    return value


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


def _fetch_project_documents(project_id: str, org_id: str, user) -> list:
    """Return latest SOW docs for a project with can_manage flag per user role."""
    raw_docs = S3DocumentService.list_documents(
        category=Document.CATEGORY_PROJECT,
        org_id=org_id,
        context_id_field="project_id",
        context_id=project_id,
    )
    can_manage = _can_write_doc(user)
    for doc in raw_docs:
        doc["can_manage"] = can_manage
    return raw_docs


def _upload_sow_files(request, project_obj: Project, org_id: str) -> list:
    """
    Upload every sow_file from the multipart request for this project.
    sow_note may come from multipart POST field OR from parsed JSON data.
    S3 path: SOW/project/<project_id>/<filename>
    Returns list of doc dicts. Empty list if no files or no permission.
    """
    files = request.FILES.getlist("sow_file")

    if not files or not _can_write_doc(request.user):
        return []

    # sow_note can be a flat multipart field or nested inside the `data` JSON
    sow_note = (
        request.POST.get("sow_note")
        or request.POST.get("change_note")
        or _parse_request_data(request).get("sow_note")
        or _parse_request_data(request).get("change_note")
        or None
    )

    uploaded = []
    for file_obj in files:
        if file_obj.size > MAX_FILE_SIZE:
            logger.warning("_upload_sow_files: %s too large (%s bytes) — skipped",
                           file_obj.name, file_obj.size)
            continue

        logger.info("_upload_sow_files: project=%s file=%s by=%s",
                    project_obj.id, file_obj.name, request.user.id)

        doc = S3DocumentService.upload_document(
            file_obj=file_obj,
            filename=file_obj.name,
            content_type=file_obj.content_type or "application/octet-stream",
            category=Document.CATEGORY_PROJECT,
            org_id=org_id,
            context_id=str(project_obj.id),
            uploaded_by=request.user,
            project=project_obj,
            change_note=sow_note,
        )
        uploaded.append(_doc_to_dict(doc, can_manage=True))

    return uploaded


def _delete_sow_docs(request, user) -> list:
    """
    Delete docs whose IDs are in:
      - delete_doc_ids flat multipart field (comma-separated)
      - OR delete_doc_ids inside the `data` JSON string
      - OR delete_doc_ids list in JSON body

    Only runs if user has write permission.
    Returns list of successfully deleted doc IDs.
    """
    if not _can_write_doc(user):
        return []

    # Try flat form field first (comma-separated string)
    raw = request.POST.get("delete_doc_ids", "").strip()
    if raw:
        doc_ids = [d.strip() for d in raw.split(",") if d.strip()]
    else:
        # Try parsed JSON body / data field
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
# CREATE PROJECT
# POST /api/v1/org/<org_id>/clients/<client_id>/users/<user_id>/projects
#
# Accepts:
#   Content-Type: application/json
#     { "project_name": "...", "resources": [...], ... }
#
#   Content-Type: multipart/form-data
#     data     = '{"project_name":"...", "resources":[...], ...}'
#     sow_file = <binary>          (repeat for multiple)
#     sow_note = "Initial SOW"     (optional)
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Create Project",
    description=(
        "Create a project. Supports **two content types**:\n\n"
        "**1. `application/json`** — project fields as a normal JSON body. "
        "No file upload in this mode.\n\n"
        "**2. `multipart/form-data`** — send project fields as a JSON string "
        "in the `data` key, and attach SOW files with the `sow_file` key "
        "(repeat the key for multiple files).\n\n"
        "**multipart body keys:**\n"
        "- `data` *(required)* — JSON string of project fields\n"
        "- `sow_file` *(optional, repeatable)* — PDF/DOC/DOCX ≤ 20 MB\n"
        "- `sow_note` *(optional)* — change note for uploaded files\n\n"
        "**JSON fields inside `data`:**\n"
        "`project_name`, `project_scope`, `description`, `project_type_id`, "
        "`delivery_manager_id`, `status_id`, `start_date`, `end_date`, "
        "`resources` (array)\n\n"
        "Document upload is restricted to Admin / Sales / Finance roles.\n\n"
        "**Response includes `documents[]`.**"
    ),
    tags=["Project"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_project(request, org_id, client_id, user_id):
    data = _parse_request_data(request)

    serializer = ProjectCreateSerializer(
        data=data,
        context={"org_id": org_id},
    )
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    with transaction.atomic():
        project = ProjectService.create_project(
            validated_data=serializer.validated_data,
            org_id=org_id,
            client_id=client_id,
            user_id=user_id,
        )

    # Upload SOW files if present (multipart only; ignored for JSON requests)
    documents = _upload_sow_files(request, project, str(org_id))

    return success_response(
        ProjectCodes.Success.PROJECT_CREATED_SUCCESSFULLY,
        data={
            "projectId":   str(project.id),
            "projectName": project.name,
            "documents":   documents,
        },
    )


# ══════════════════════════════════════════════════════════════════════════════
# GET PROJECT DETAIL
# GET /api/v1/org/<org_id>/projects/<project_id>
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Get Project Detail",
    description=(
        "Fetch full project details including SOW documents.\n\n"
        "Each document in `documents[]` contains:\n"
        "- `id` — use as doc_id to delete / download\n"
        "- `file_name`, `url`, `version`, `change_note`, `created_at`\n"
        "- `can_manage` — `true` for Admin/Sales/Finance\n\n"
        "All authenticated users can call this endpoint."
    ),
    tags=["Project"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_detail(request, org_id, project_id):
    logger.info("get_project_detail project=%s org=%s", project_id, org_id)

    project    = ProjectService.get_project_detail(project_id, org_id)
    serializer = ProjectDetailSerializer(project)
    data       = dict(serializer.data)

    data["documents"] = _fetch_project_documents(str(project_id), str(org_id), request.user)

    return success_response(ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY, data=data)


# ══════════════════════════════════════════════════════════════════════════════
# UPDATE PROJECT
# PUT /api/v1/org/<org_id>/clients/<client_id>/users/<user_id>/projects/<project_id>
#
# Accepts:
#   Content-Type: application/json
#     { "project_name": "...", "delete_doc_ids": ["uuid1"], ... }
#
#   Content-Type: multipart/form-data
#     data           = '{"project_name":"...", "delete_doc_ids":["uuid1"], ...}'
#     sow_file       = <binary>    (repeat for multiple new uploads)
#     sow_note       = "v2 SOW"   (optional)
#     delete_doc_ids = "uuid1,uuid2"  (alternative flat form field)
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Update Project",
    description=(
        "Update project fields and manage SOW documents in one request.\n\n"
        "**Supports two content types:**\n\n"
        "**1. `application/json`** — send updated fields + `delete_doc_ids` "
        "list as a normal JSON body. No file upload.\n\n"
        "**2. `multipart/form-data`** — send project fields as a JSON string "
        "in the `data` key, with optional new file uploads and deletions.\n\n"
        "**multipart body keys:**\n"
        "- `data` — JSON string with updated project fields + optional "
        "`delete_doc_ids` array\n"
        "- `sow_file` *(optional, repeatable)* — new files to upload\n"
        "- `sow_note` *(optional)* — change note for new uploads\n"
        "- `delete_doc_ids` *(optional)* — comma-separated doc IDs to delete "
        "(alternative to putting them inside `data`)\n\n"
        "**Response includes `documents[]`** — full current list after update."
    ),
    tags=["Project"],
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project(request, org_id, client_id, user_id, project_id):
    data    = _parse_request_data(request)
    project = ProjectService.get_project_detail(project_id, org_id)

    serializer = ProjectUpdateSerializer(
        instance=project,
        data=data,
        context={"org_id": org_id, "client_id": client_id, "user_id": user_id},
    )
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("update_project project=%s org=%s", project_id, org_id)
    serializer.save()

    deleted_ids    = _delete_sow_docs(request, request.user)
    newly_uploaded = _upload_sow_files(request, project, str(org_id))
    all_documents  = _fetch_project_documents(str(project_id), str(org_id), request.user)

    return success_response(
        ProjectCodes.Success.PROJECT_UPDATED_SUCCESSFULLY,
        data={
            "projectId":       str(project.id),
            "deleted_doc_ids": deleted_ids,
            "new_documents":   newly_uploaded,
            "documents":       all_documents,
        },
    )


# ══════════════════════════════════════════════════════════════════════════════
# DELETE PROJECT
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(summary="Delete Project", tags=["Project"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_project(request, org_id, client_id, user_id, project_id):
    logger.info("delete_project project=%s org=%s by user=%s", project_id, org_id, user_id)
    project = ProjectService.delete_project(project_id, org_id, client_id, user_id)
    return success_response(
        ProjectCodes.Success.PROJECT_DELETED_SUCCESSFULLY,
        data={"projectId": str(project.id)},
    )


# ══════════════════════════════════════════════════════════════════════════════
# PROJECTS HUB & DROPDOWNS  (unchanged)
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(summary="Projects Hub", request=ListProjectsHubRequestSerializer, tags=["Project"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def get_projects_hub(request, org_id):
    serializer = ListProjectsHubRequestSerializer(data=request.data or {})
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("get_projects_hub org=%s", org_id)
    result = ProjectService.get_projects_hub(serializer.validated_data, org_id)
    return success_response(ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY, data=result)


@extend_schema(summary="Project Dropdown (by Client)", tags=["Dropdown"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_dropdown(request, org_id, client_id):
    logger.info("get_project_dropdown org=%s client=%s", org_id, client_id)
    return success_response(
        ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY,
        data=get_project_dropdown_service(org_id, client_id),
    )


@extend_schema(summary="Organisation Projects Dropdown", tags=["Dropdown"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_org_project_dropdown(request, org_id):
    logger.info("get_org_project_dropdown org=%s", org_id)
    return success_response(
        ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY,
        data=get_org_project_dropdown_service(org_id),
    )


# ══════════════════════════════════════════════════════════════════════════════
# REVIEWER  (unchanged)
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(summary="Add or Update Reviewer", tags=["Project"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def add_or_update_reviewer(request, project_id):
    project = get_object_or_404(Project, id=project_id, is_deleted=False)
    reviewer_obj, created = ReviewerService.upsert_reviewer(project, request.data)
    code = (
        ProjectCodes.Success.REVIEWER_CREATED_SUCCESSFULLY if created
        else ProjectCodes.Success.REVIEWER_UPDATED_SUCCESSFULLY
    )
    return success_response(code, data=ProjectReviewerSerializer(reviewer_obj).data)


@extend_schema(summary="Get Reviewer", tags=["Project"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_add_reviewer(request, project_id):
    project = get_object_or_404(Project, id=project_id)
    return success_response(
        ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY,
        data=ReviewerService.get_reviewer_data(project),
    )


# ══════════════════════════════════════════════════════════════════════════════
# RESOURCE ALLOCATION  (unchanged)
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(summary="Get Resource Allocation Detail", tags=["Project"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_resource_allocation_detail(request, org_id, project_id):
    logger.info("get_project_resource_allocation_detail project=%s", project_id)
    overview = ResourceAllocationService.get_project_allocation_overview(
        project_id=str(project_id), org_id=str(org_id)
    )
    if overview is None:
        raise AppException(ProjectCodes.NotFound.PROJECT_NOT_FOUND)
    is_fixed = overview.pop("is_fixed", False)
    return success_response(
        ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY,
        data=[] if is_fixed else overview,
    )


def _validate_allocations(allocations):
    if not allocations or not isinstance(allocations, list):
        raise AppException(ProjectCodes.Validation.RESOURCE_ALLOCATION_ERROR)
    for item in allocations:
        if not item.get("designation_id"):
            raise AppException(ProjectCodes.Validation.RESOURCE_ALLOCATION_ERROR)
        users = item.get("users")
        if not users or not isinstance(users, list):
            raise AppException(ProjectCodes.Validation.RESOURCE_ALLOCATION_ERROR)
        for user_item in users:
            if not user_item.get("id"):
                raise AppException(ProjectCodes.Validation.RESOURCE_ALLOCATION_ERROR)
            for date_entry in user_item.get("allocated_dates") or []:
                if not date_entry.get("start_date") or not date_entry.get("end_date"):
                    raise AppException(ProjectCodes.Validation.RESOURCE_ALLOCATION_ERROR)


@extend_schema(summary="Save Resource Allocation", tags=["Project"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def save_resource_allocation(request, org_id, project_id, user_id):
    _validate_allocations(request.data.get("allocations"))
    performed_by = User.objects.filter(id=str(user_id), is_active=True, is_deleted=False).first()
    result = ResourceAllocationService.save_bulk_allocation(
        project_id=str(project_id), org_id=str(org_id),
        allocations=request.data["allocations"], performed_by=performed_by,
    )
    return success_response(ProjectCodes.Success.RESOURCE_ALLOCATION_SAVED_SUCCESSFULLY, data=result)


@extend_schema(summary="Extend Resource Allocation", tags=["Project"])
@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def extend_resource_allocation(request, org_id, project_id, user_id):
    extensions = request.data.get("extensions")
    if not extensions or not isinstance(extensions, list):
        raise AppException(ProjectCodes.Validation.RESOURCE_ALLOCATION_ERROR)
    for item in extensions:
        if not item.get("assignment_id") or not item.get("start_date") or not item.get("end_date"):
            raise AppException(ProjectCodes.Validation.RESOURCE_ALLOCATION_ERROR)

    performed_by = User.objects.filter(id=str(user_id), is_active=True, is_deleted=False).first()
    result = ResourceAllocationService.extend_allocation(
        project_id=str(project_id), org_id=str(org_id),
        extensions=extensions, performed_by=performed_by,
    )
    return success_response(ProjectCodes.Success.RESOURCE_ALLOCATION_SAVED_SUCCESSFULLY, data=result)


# ══════════════════════════════════════════════════════════════════════════════
# CONSOLIDATION  (unchanged)
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Get Project Consolidation",
    tags=["Consolidation"],
    parameters=[
        OpenApiParameter("month", type=str, location="query", required=False),
        OpenApiParameter("year",  type=int, location="query", required=False),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_consolidation(request, org_id, project_id):
    project = get_object_or_404(Project, id=project_id, is_deleted=False)
    month   = request.query_params.get("month", datetime.now().strftime("%B"))
    year    = int(request.query_params.get("year",  datetime.now().year))
    return success_response(
        ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY,
        data=ConsolidationService.get_project_consolidation(project, org_id, month, year),
    )


@extend_schema(
    summary="Get Org Consolidation",
    tags=["Consolidation"],
    parameters=[
        OpenApiParameter("month", type=str, location="query", required=False),
        OpenApiParameter("year",  type=int, location="query", required=False),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_org_consolidation(request, org_id):
    month = request.query_params.get("month", datetime.now().strftime("%B"))
    year  = int(request.query_params.get("year",  datetime.now().year))
    return success_response(
        ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY,
        data=ConsolidationService.get_org_consolidation(org_id, month, year),
    )
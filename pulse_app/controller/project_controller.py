"""
pulse_app/controller/project_controller.py

DOCUMENT BEHAVIOUR PER ENDPOINT:
  POST   /org/.../projects                 → create_project
         Upload SOW files in same request. Response includes documents[].

  GET    /org/<org_id>/projects/<id>       → get_project_detail
         Returns project detail + documents[] with can_manage flag.
         can_manage=true  → Admin/Sales/Finance → eye icon + Download + Delete
         can_manage=false → all other roles     → eye icon only

  PUT    /org/.../projects/<id>            → update_project
         Upload new SOW files + delete existing docs in same request.
         delete_doc_ids: comma-separated (flat field) or array inside data JSON.
         Response includes updated documents[].

  DELETE /org/.../project/<id>             → delete_project
         Soft-deletes the project AND deletes ALL its SOW documents from S3.

PERMISSIONS:
  Admin, Sales, Finance  → upload / update / download / delete docs
  All other roles        → view only (can_manage=false)

S3 PATH  : SOW/project/<project_id>/<uuid>_<filename>
doc_type : always Document.DOC_TYPE_SOW ("SOW")
"""
import json
import logging
from datetime import datetime

from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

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
    raw_docs   = S3DocumentService.list_documents(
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
    Upload every sow_file from multipart request.
    S3 path: SOW/project/<project_id>/<filename>
    doc_type: SOW always.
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

        logger.info("_upload_sow_files: project=%s file=%s by=%s",
                    project_obj.id, file_obj.name, request.user.id)

        doc = S3DocumentService.upload_document(
            file_obj=file_obj,
            filename=file_obj.name,
            content_type=file_obj.content_type or "application/octet-stream",
            category=Document.CATEGORY_PROJECT,
            doc_type=Document.DOC_TYPE_SOW,       # always SOW
            org_id=org_id,
            context_id=str(project_obj.id),
            uploaded_by=request.user,
            project=project_obj,
            change_note=sow_note,
            folder_prefix=f"SOW/project/{project_obj.id}",
        )
        uploaded.append(_doc_to_dict(doc, can_manage=True))

    return uploaded


def _delete_sow_docs(request, user) -> list:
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


def _delete_all_project_docs(project_id: str, org_id: str, user):
    """Delete ALL SOW documents for a project. Called when project is deleted."""
    docs = Document.objects.filter(
        category=Document.CATEGORY_PROJECT,
        org_id=org_id,
        project_id=project_id,
        is_deleted=False,
    )
    for doc in docs:
        try:
            S3DocumentService.delete_document(str(doc.id), user)
            logger.info("_delete_all_project_docs: deleted doc=%s for project=%s",
                        doc.id, project_id)
        except Exception as exc:
            logger.warning("_delete_all_project_docs: failed doc=%s — %s", doc.id, exc)


# ══════════════════════════════════════════════════════════════════════════════
# CREATE PROJECT
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Create Project",
    description=(
        "Create a project. Supports two content types:\n\n"
        "**`application/json`** — project fields as JSON. No file upload.\n\n"
        "**`multipart/form-data`** — send fields as JSON string in `data` key "
        "+ `sow_file` (repeatable) + `sow_note`.\n\n"
        "doc_type is always set to **SOW**.\n"
        "S3 path: `SOW/project/<project_id>/<filename>`\n\n"
        "Doc upload: Admin/Sales/Finance only.\n"
        "**Response includes `documents[]`.**"
    ),
    tags=["Project"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_project(request, org_id, client_id, user_id):
    data = _parse_request_data(request)

    serializer = ProjectCreateSerializer(data=data, context={"org_id": org_id})
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    with transaction.atomic():
        project = ProjectService.create_project(
            validated_data=serializer.validated_data,
            org_id=org_id,
            client_id=client_id,
            user_id=user_id,
        )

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
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Get Project Detail",
    description=(
        "Fetch full project details including SOW documents.\n\n"
        "**`documents[]` fields:**\n"
        "- `id` — use as `doc_id` for download/delete\n"
        "- `doc_type` — always `SOW`\n"
        "- `file_name`, `url` (pre-signed for eye icon), `version`, "
        "`change_note`, `created_at`\n"
        "- `can_manage`:\n"
        "  - `true` → Admin/Sales/Finance → show **eye icon + Download + Delete**\n"
        "  - `false` → all other roles → show **eye icon only**\n\n"
        "All authenticated users can call this."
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
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Update Project",
    description=(
        "Update project fields and manage SOW documents in **one request**.\n\n"
        "**`application/json`:**\n"
        "```json\n"
        '{ "project_name": "...", "delete_doc_ids": ["uuid1"] }\n'
        "```\n\n"
        "**`multipart/form-data`:**\n"
        "- `data` — JSON string with updated fields + optional `delete_doc_ids`\n"
        "- `sow_file` *(repeatable)* — new files to upload\n"
        "- `sow_note` *(optional)*\n"
        "- `delete_doc_ids` *(optional)* — comma-separated IDs to delete\n\n"
        "**Response includes `documents[]`** — full list after update.\n\n"
        "Doc actions: Admin/Sales/Finance only."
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

@extend_schema(
    summary="Delete Project",
    description=(
        "Soft-delete a project and **permanently delete all its SOW documents** from S3."
    ),
    tags=["Project"],
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_project(request, org_id, client_id, user_id, project_id):
    logger.info("delete_project project=%s org=%s by user=%s", project_id, org_id, user_id)

    # Delete all SOW docs from S3 before soft-deleting the project
    _delete_all_project_docs(str(project_id), str(org_id), request.user)

    project = ProjectService.delete_project(project_id, org_id, client_id, user_id)
    return success_response(
        ProjectCodes.Success.PROJECT_DELETED_SUCCESSFULLY,
        data={"projectId": str(project.id)},
    )


# ══════════════════════════════════════════════════════════════════════════════
# PROJECTS HUB & DROPDOWNS
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(summary="Projects Hub", request=ListProjectsHubRequestSerializer, tags=["Project"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def get_projects_hub(request, org_id):
    serializer = ListProjectsHubRequestSerializer(data=request.data or {})
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)
    result = ProjectService.get_projects_hub(serializer.validated_data, org_id)
    return success_response(ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY, data=result)


@extend_schema(summary="Project Dropdown (by Client)", tags=["Dropdown"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_dropdown(request, org_id, client_id):
    return success_response(
        ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY,
        data=get_project_dropdown_service(org_id, client_id),
    )


@extend_schema(summary="Organisation Projects Dropdown", tags=["Dropdown"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_org_project_dropdown(request, org_id):
    return success_response(
        ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY,
        data=get_org_project_dropdown_service(org_id),
    )


# ══════════════════════════════════════════════════════════════════════════════
# REVIEWER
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
# RESOURCE ALLOCATION
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(summary="Get Resource Allocation Detail", tags=["Project"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_resource_allocation_detail(request, org_id, project_id):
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
# CONSOLIDATION
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Get Project Consolidation", tags=["Consolidation"],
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
    year    = int(request.query_params.get("year", datetime.now().year))
    return success_response(
        ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY,
        data=ConsolidationService.get_project_consolidation(project, org_id, month, year),
    )


@extend_schema(
    summary="Get Org Consolidation", tags=["Consolidation"],
    parameters=[
        OpenApiParameter("month", type=str, location="query", required=False),
        OpenApiParameter("year",  type=int, location="query", required=False),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_org_consolidation(request, org_id):
    month = request.query_params.get("month", datetime.now().strftime("%B"))
    year  = int(request.query_params.get("year", datetime.now().year))
    return success_response(
        ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY,
        data=ConsolidationService.get_org_consolidation(org_id, month, year),
    )
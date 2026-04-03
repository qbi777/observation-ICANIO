"""
pulse_app/controller/project_controller.py

FILE SIZE VALIDATION — same as client_controller:
  Max 20 MB per file.
  Files over 20 MB → rejected with clear error.
  Valid files in same request → still uploaded.
  rejected_files[] in response → frontend shows per-file error.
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
from pulse_app.utils.document_upload_helper import (
    upload_sow_files_from_request,
    delete_sow_docs_from_request,
    fetch_documents_for_response,
)

from pulse_app.model import Project
from pulse_app.model.document import Document
from pulse_app.model.user import User
from pulse_app.service.s3_service import S3DocumentService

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
from pulse_app.utils.review_cycle_validator import validate_review_period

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


# ── Delete all project docs (cascade on project delete) ───────────────────────

def _delete_all_project_docs(project_id: str, org_id: str, user):
    docs = Document.objects.filter(
        category=Document.CATEGORY_PROJECT,
        org_id=org_id,
        project_id=project_id,
        is_deleted=False,
    )
    count = 0
    for doc in docs:
        try:
            S3DocumentService.delete_document(str(doc.id), user)
            count += 1
        except Exception as exc:
            logger.warning("_delete_all_project_docs: failed doc=%s — %s", doc.id, exc)
    logger.info("_delete_all_project_docs: deleted %s docs for project=%s", count, project_id)


# ══════════════════════════════════════════════════════════════════════════════
# CREATE PROJECT
# POST /api/v1/org/<org_id>/clients/<client_id>/users/<user_id>/projects
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Create Project",
    description=(
        "Create a project with optional SOW document upload.\n\n"
        "**Content-Type: multipart/form-data**\n"
        "- `data` — JSON string with all project fields\n"
        "- `sow_file` — File, repeat for multiple (PDF/DOC/DOCX)\n"
        "- `sow_note` — Text (optional)\n\n"
        "**File size limit: 20 MB per file.**\n"
        "Files over 20 MB are rejected — others still upload.\n"
        "Check `rejected_files[]` in response for per-file errors."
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

    uploaded, rejected = upload_sow_files_from_request(
        request=request,
        owner_obj=project,
        org_id=str(org_id),
        category=Document.CATEGORY_PROJECT,
        folder_prefix=f"SOW/project/{project.id}",
    )

    if rejected:
        logger.warning(
            "create_project: %s files rejected for project=%s",
            len(rejected), project.id,
        )

    return success_response(
        ProjectCodes.Success.PROJECT_CREATED_SUCCESSFULLY,
        data={
            "projectId":      str(project.id),
            "projectName":    project.name,
            "documents":      uploaded,
            "rejected_files": rejected,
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
        "`can_manage=true` → Admin/Sales/Finance → show Download, Remove, Replace.\n"
        "`can_manage=false` → other roles → View only."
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

    data["documents"] = fetch_documents_for_response(
        context_id=str(project_id),
        org_id=str(org_id),
        category=Document.CATEGORY_PROJECT,
        context_id_field="project_id",
        user=request.user,
    )

    return success_response(ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY, data=data)


# ══════════════════════════════════════════════════════════════════════════════
# UPDATE PROJECT
# PUT /api/v1/org/<org_id>/clients/<client_id>/users/<user_id>/projects/<project_id>
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Update Project",
    description=(
        "Update project fields and manage SOW documents in one request.\n\n"
        "**multipart/form-data keys:**\n"
        "- `data` — JSON string with updated fields\n"
        "- `sow_file` — new File(s) (repeat for multiple)\n"
        "- `sow_note` — change note\n"
        "- `delete_doc_ids` — comma-separated IDs to delete\n\n"
        "**File size limit: 20 MB per file.**\n"
        "Check `rejected_files[]` in response for per-file errors."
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

    deleted_ids = delete_sow_docs_from_request(request, request.user)

    newly_uploaded, rejected = upload_sow_files_from_request(
        request=request,
        owner_obj=project,
        org_id=str(org_id),
        category=Document.CATEGORY_PROJECT,
        folder_prefix=f"SOW/project/{project_id}",
    )

    if rejected:
        logger.warning(
            "update_project: %s files rejected for project=%s",
            len(rejected), project_id,
        )

    all_documents = fetch_documents_for_response(
        context_id=str(project_id),
        org_id=str(org_id),
        category=Document.CATEGORY_PROJECT,
        context_id_field="project_id",
        user=request.user,
    )

    return success_response(
        ProjectCodes.Success.PROJECT_UPDATED_SUCCESSFULLY,
        data={
            "projectId":       str(project.id),
            "deleted_doc_ids": deleted_ids,
            "new_documents":   newly_uploaded,
            "documents":       all_documents,
            "rejected_files":  rejected,
        },
    )


# ══════════════════════════════════════════════════════════════════════════════
# DELETE PROJECT
# DELETE /api/v1/org/.../project/<project_id>
# ══════════════════════════════════════════════════════════════════════════════

@extend_schema(
    summary="Delete Project",
    description="Soft-delete project and permanently delete all its SOW documents from S3.",
    tags=["Project"],
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_project(request, org_id, client_id, user_id, project_id):
    logger.info("delete_project project=%s org=%s by user=%s", project_id, org_id, user_id)

    _delete_all_project_docs(str(project_id), str(org_id), request.user)
    project = ProjectService.delete_project(project_id, org_id, client_id, user_id)

    return success_response(
        ProjectCodes.Success.PROJECT_DELETED_SUCCESSFULLY,
        data={"projectId": str(project.id)},
    )


# ══════════════════════════════════════════════════════════════════════════════
# PROJECTS HUB & DROPDOWNS (unchanged)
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
# REVIEWER (unchanged)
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
# RESOURCE ALLOCATION (unchanged)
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
# CONSOLIDATION (unchanged)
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
"""
pulse_app/controller/project_controller.py
"""
import logging
from datetime import datetime

from pulse_app.constants.project import ProjectCodes, TechCodes, PECodes, DevOpsCodes
from pulse_app.utils.exception_handler import (
    AppException,
    success_response,
    validation_error_response,
)

from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.model import Project
from pulse_app.model.project_execution_models import (
    ProjectExecutionCategory,
    ProjectExecutionOutcome,
    ProjectExecutionSubOutcome,
    ProjectExecutionReview,
)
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


# ── Project CRUD ──────────────────────────────────────────────────────────────

@extend_schema(summary="Create Project", request=ProjectCreateSerializer, tags=["Project"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_project(request, org_id, client_id, user_id):
    serializer = ProjectCreateSerializer(
        data=request.data,
        context={"request": request, "org_id": org_id, "client_id": client_id, "user_id": user_id},
    )
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("create_project org=%s client=%s user=%s", org_id, client_id, user_id)
    with transaction.atomic():
        project = serializer.save()
    return success_response(
        ProjectCodes.Success.PROJECT_CREATED_SUCCESSFULLY,
        data={"projectId": str(project.id), "projectName": project.name},
    )


@extend_schema(summary="Get Project Detail", tags=["Project"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_detail(request, org_id, project_id):
    logger.info("get_project_detail project=%s org=%s", project_id, org_id)
    project    = ProjectService.get_project_detail(project_id, org_id)
    serializer = ProjectDetailSerializer(project)
    return success_response(ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY, data=serializer.data)


@extend_schema(summary="Update Project", request=ProjectUpdateSerializer, tags=["Project"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project(request, org_id, client_id, user_id, project_id):
    project    = ProjectService.get_project_detail(project_id, org_id)
    serializer = ProjectUpdateSerializer(
        instance=project, data=request.data,
        context={"org_id": org_id, "client_id": client_id, "user_id": user_id},
    )
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("update_project project=%s org=%s", project_id, org_id)
    serializer.save()
    return success_response(ProjectCodes.Success.PROJECT_UPDATED_SUCCESSFULLY, data={"projectId": str(project.id)})


@extend_schema(summary="Delete Project", tags=["Project"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_project(request, org_id, client_id, user_id, project_id):
    logger.info("delete_project project=%s org=%s by user=%s", project_id, org_id, user_id)
    project = ProjectService.delete_project(project_id, org_id, client_id, user_id)
    return success_response(ProjectCodes.Success.PROJECT_DELETED_SUCCESSFULLY, data={"projectId": str(project.id)})


# ── Projects Hub & Dropdowns ──────────────────────────────────────────────────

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


# ── Reviewer ──────────────────────────────────────────────────────────────────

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
    logger.info("get_add_reviewer project=%s", project_id)
    return success_response(
        ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY,
        data=ReviewerService.get_reviewer_data(project),
    )


# ── Resource Allocation ───────────────────────────────────────────────────────

@extend_schema(summary="Get Resource Allocation Detail", tags=["Project"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_resource_allocation_detail(request, org_id, project_id):
    logger.info("get_project_resource_allocation_detail project=%s org=%s", project_id, org_id)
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
    from pulse_app.model.user import User
    performed_by = User.objects.filter(id=str(user_id), is_active=True, is_deleted=False).first()
    logger.info("save_resource_allocation project=%s org=%s by user=%s", project_id, org_id, user_id)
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

    from pulse_app.model.user import User
    performed_by = User.objects.filter(id=str(user_id), is_active=True, is_deleted=False).first()
    logger.info("extend_resource_allocation project=%s org=%s by user=%s", project_id, org_id, user_id)
    result = ResourceAllocationService.extend_allocation(
        project_id=str(project_id), org_id=str(org_id),
        extensions=extensions, performed_by=performed_by,
    )
    return success_response(ProjectCodes.Success.RESOURCE_ALLOCATION_SAVED_SUCCESSFULLY, data=result)


# ── Consolidation ─────────────────────────────────────────────────────────────
# API:
#   GET /api/v1/org/{org_id}/projects/{project_id}/consolidation?month=March&year=2026
#   GET /api/v1/org/{org_id}/consolidation?month=March&year=2026
#
# Both `month` and `year` are optional — default to current month / year.
# ═══════════════════════════════════════════════════════════════════════════════
# FILE 1 — pulse_app/service/project_service.py
#
# Replace the existing ConsolidationService class with this.
# The only change: both methods now accept and forward `year`.
# ═══════════════════════════════════════════════════════════════════════════════

from datetime import datetime
from pulse_app.model.project import Project
from pulse_app.service.consolidation_service import upsert_consolidation
from pulse_app.serializers.project_consolidation_serializer import ProjectConsolidationSerializer


class ConsolidationService:

    @staticmethod
    def get_project_consolidation(project, org_id, month, year):
        """
        Returns consolidation response dict for a single project.
        year is passed through so upsert_consolidation can scope
        the review queries to the correct cycle.
        """
        consolidation = upsert_consolidation(
            project=project,
            org_id=org_id,
            month=month,
            year=year,
        )
        serializer = ProjectConsolidationSerializer(consolidation)
        return {
            "org_id":       str(org_id),
            "project_id":   str(project.id),
            "project_name": project.name,
            "month":        month,
            "year":         year,
            "data":         serializer.data,
        }

    @staticmethod
    def get_org_consolidation(org_id, month, year):
        """
        Returns consolidation response dict for all projects in an org.
        """
        projects = Project.objects.filter(organization_id=org_id, is_deleted=False)
        results  = []
        for project in projects:
            consolidation = upsert_consolidation(
                project=project,
                org_id=org_id,
                month=month,
                year=year,
            )
            serializer = ProjectConsolidationSerializer(consolidation)
            results.append({
                "project_id":   str(project.id),
                "project_name": project.name,
                **serializer.data,
            })
        return {"org_id": str(org_id), "month": month, "year": year, "data": results}


# ═══════════════════════════════════════════════════════════════════════════════
# FILE 2 — pulse_app/controller/project_controller.py
#
# Replace the two consolidation views with these.
# Both now read `year` from query params (defaults to current year).
#
# API shape:
#   GET /api/v1/org/{org_id}/projects/{project_id}/consolidation?month=March&year=2026
#   GET /api/v1/org/{org_id}/consolidation?month=March&year=2026
#
# `month` defaults to current month name  (e.g. "March")
# `year`  defaults to current year        (e.g. 2026)
# ═══════════════════════════════════════════════════════════════════════════════

import logging
from datetime import datetime
from drf_spectacular.utils import extend_schema, OpenApiParameter
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from django.shortcuts import get_object_or_404

from pulse_app.model.project import Project
from pulse_app.constants.project.project_codes import ProjectCodes
from pulse_app.utils.exception_handler import success_response
from pulse_app.service.project_service import ConsolidationService

logger = logging.getLogger(__name__)


@extend_schema(
    summary="Get Project Consolidation",
    tags=["Consolidation"],
    parameters=[
        OpenApiParameter(name="month", type=str, location="query",
                         description="Month name, e.g. March", required=False),
        OpenApiParameter(name="year",  type=int, location="query",
                         description="4-digit year, e.g. 2026",  required=False),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_consolidation(request, org_id, project_id):
    project = get_object_or_404(Project, id=project_id, is_deleted=False)
    month   = request.query_params.get("month", datetime.now().strftime("%B"))
    year    = int(request.query_params.get("year",  datetime.now().year))
    logger.info("get_project_consolidation project=%s month=%s year=%s", project_id, month, year)
    return success_response(
        ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY,
        data=ConsolidationService.get_project_consolidation(project, org_id, month, year),
    )


@extend_schema(
    summary="Get Org Consolidation",
    tags=["Consolidation"],
    parameters=[
        OpenApiParameter(name="month", type=str, location="query",
                         description="Month name, e.g. March", required=False),
        OpenApiParameter(name="year",  type=int, location="query",
                         description="4-digit year, e.g. 2026",  required=False),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_org_consolidation(request, org_id):
    month = request.query_params.get("month", datetime.now().strftime("%B"))
    year  = int(request.query_params.get("year",  datetime.now().year))
    logger.info("get_org_consolidation org=%s month=%s year=%s", org_id, month, year)
    return success_response(
        ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY,
        data=ConsolidationService.get_org_consolidation(org_id, month, year),
    )
"""
pulse_app/controller/project_controller.py
"""
import logging
from datetime import datetime

from pulse_app.constants.project import ProjectCodes, TechCodes, PECodes, DevOpsCodes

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
    ProjectExecutionService,
    PECategoryService,
    PEOutcomeService,
    PESubOutcomeService,
)
from pulse_app.service.dropdown_service import (
    get_project_dropdown_service,
    get_org_project_dropdown_service,
)
from pulse_app.service.resource_allocation_service import ResourceAllocationService
from pulse_app.utils.review_cycle_validator import validate_review_period
from pulse_app.utils.exception_handler import AppException, success_response, validation_error_response
from pulse_app.utils.project_response import build_project_response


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
    return build_project_response(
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
    project = ProjectService.get_project_detail(project_id, org_id)
    serializer = ProjectUpdateSerializer(
        instance=project,
        data=request.data,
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
    return success_response(ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY, data=get_project_dropdown_service(org_id, client_id))


@extend_schema(summary="Organisation Projects Dropdown", tags=["Dropdown"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_org_project_dropdown(request, org_id):
    logger.info("get_org_project_dropdown org=%s", org_id)
    return success_response(ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY, data=get_org_project_dropdown_service(org_id))


# ── Reviewer ──────────────────────────────────────────────────────────────────

@extend_schema(summary="Add or Update Reviewer", tags=["Project"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def add_or_update_reviewer(request, project_id):
    project = get_object_or_404(Project, id=project_id, is_deleted=False)
    reviewer_obj, created = ReviewerService.upsert_reviewer(project, request.data)
    code = ProjectCodes.Success.REVIEWER_CREATED_SUCCESSFULLY if created else ProjectCodes.Success.REVIEWER_UPDATED_SUCCESSFULLY
    return success_response(code, data=ProjectReviewerSerializer(reviewer_obj).data)


@extend_schema(summary="Get Reviewer", tags=["Project"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_add_reviewer(request, project_id):
    project = get_object_or_404(Project, id=project_id)
    logger.info("get_add_reviewer project=%s", project_id)
    return success_response(ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY, data=ReviewerService.get_reviewer_data(project))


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
    return success_response(ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY, data=[] if is_fixed else overview)


def _validate_allocations(allocations):
    """Raise AppException if allocation payload is structurally invalid."""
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

@extend_schema(summary="Get Project Consolidation", tags=["Consolidation"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_consolidation(request, org_id, project_id):
    project = get_object_or_404(Project, id=project_id, is_deleted=False)
    month   = request.query_params.get("month", datetime.now().strftime("%B"))
    logger.info("get_project_consolidation project=%s month=%s", project_id, month)
    return success_response(
        ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY,
        data=ConsolidationService.get_project_consolidation(project, org_id, month),
    )


@extend_schema(summary="Get Org Consolidation", tags=["Consolidation"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_org_consolidation(request, org_id):
    month = request.query_params.get("month", datetime.now().strftime("%B"))
    logger.info("get_org_consolidation org=%s month=%s", org_id, month)
    return success_response(
        ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY,
        data=ConsolidationService.get_org_consolidation(org_id, month),
    )


# ── Project Execution — GET ───────────────────────────────────────────────────

@extend_schema(summary="Get Project Execution", tags=["Project Execution"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_execution(request, org_id, project_id):
    now   = datetime.now()
    month = request.query_params.get("month", now.strftime("%B"))
    year  = int(request.query_params.get("year", now.year))

    project = get_object_or_404(Project, id=project_id, is_deleted=False)
    invalid = validate_review_period(project, month, year)
    if invalid:
        return invalid

    logger.info("get_project_execution project=%s month=%s year=%s", project_id, month, year)
    data = ProjectExecutionService.get_execution_tree(project, org_id, month, year)
    return success_response(ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY, data=data)


# ── Project Execution — Review ────────────────────────────────────────────────

@extend_schema(summary="Create / Update Project Execution Review", tags=["Project Execution"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_or_update_project_execution_review(request, org_id, user_id, project_id):
    outcome_id     = request.data.get("outcome")
    sub_outcome_id = request.data.get("sub_outcome")
    status_val     = request.data.get("status")
    month          = request.data.get("month")
    year           = request.data.get("year")
    comments       = request.data.get("comments", "")

    if not outcome_id or not status_val or status_val not in ["yes", "no"] or not month or not year:
        raise AppException(PECodes.Validation.PE_REVIEW_ERROR)

    project     = get_object_or_404(Project, id=project_id)
    outcome     = get_object_or_404(ProjectExecutionOutcome, id=outcome_id, is_deleted=False)
    sub_outcome = get_object_or_404(ProjectExecutionSubOutcome, id=sub_outcome_id, is_deleted=False) if sub_outcome_id else None

    logger.info("create_or_update_pe_review project=%s outcome=%s month=%s", project_id, outcome_id, month)
    data = ProjectExecutionService.upsert_review(
        project, org_id, outcome, sub_outcome, status_val, month, year, comments, request.user
    )
    return build_project_response(PECodes.Success.PE_REVIEW_CREATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Update Project Execution Review", tags=["Project Execution"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project_execution_review(request, org_id, user_id, review_id):
    review     = get_object_or_404(ProjectExecutionReview, id=review_id)
    status_val = request.data.get("status", review.status)
    comments   = request.data.get("comments", review.comments)

    if status_val not in ["yes", "no"]:
        raise AppException(PECodes.Validation.PE_REVIEW_ERROR)

    logger.info("update_pe_review review=%s", review_id)
    data = ProjectExecutionService.update_review(review, status_val, comments, request.user)
    return build_project_response(PECodes.Success.PE_REVIEW_UPDATED_SUCCESSFULLY, data=data)


# ── PE Category ───────────────────────────────────────────────────────────────

@extend_schema(summary="Create Project Execution Category", tags=["Project Execution"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_project_execution_category(request, org_id, user_id):
    logger.info("create_pe_category org=%s", org_id)
    with transaction.atomic():
        data = PECategoryService.create(
            org_id,
            request.data.get("name", "").strip(),
            request.data.get("weight_percentage"),
            request.user,
        )
    return build_project_response(PECodes.Success.PE_CATEGORY_CREATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Update Project Execution Category", tags=["Project Execution"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project_execution_category(request, org_id, user_id, category_id):
    category = get_object_or_404(ProjectExecutionCategory, id=category_id, is_deleted=False)
    logger.info("update_pe_category id=%s org=%s", category_id, org_id)
    data = PECategoryService.update(
        category, org_id,
        request.data.get("name", category.name).strip(),
        request.data.get("weight_percentage", category.weight_percentage),
        request.user,
    )
    return build_project_response(PECodes.Success.PE_CATEGORY_UPDATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Delete Project Execution Category", tags=["Project Execution"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_project_execution_category(request, org_id, user_id, category_id):
    category = get_object_or_404(ProjectExecutionCategory, id=category_id, is_deleted=False)
    logger.info("delete_pe_category id=%s", category_id)
    with transaction.atomic():
        data = PECategoryService.delete(category, request.user)
    return build_project_response(PECodes.Success.PE_CATEGORY_DELETED_SUCCESSFULLY, data=data)


# ── PE Outcome ────────────────────────────────────────────────────────────────

@extend_schema(summary="Create Project Execution Outcome", tags=["Project Execution"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_project_execution_outcome(request, org_id, user_id):
    category = get_object_or_404(ProjectExecutionCategory, id=request.data.get("category"), is_deleted=False)
    logger.info("create_pe_outcome category=%s", category.id)
    with transaction.atomic():
        data = PEOutcomeService.create(
            org_id, category,
            request.data.get("name", "").strip(),
            request.data.get("weight_percentage"),
            request.user,
        )
    return build_project_response(PECodes.Success.PE_OUTCOME_CREATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Update Project Execution Outcome", tags=["Project Execution"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project_execution_outcome(request, org_id, user_id, outcome_id):
    outcome = get_object_or_404(ProjectExecutionOutcome, id=outcome_id, is_deleted=False)
    logger.info("update_pe_outcome id=%s", outcome_id)
    data = PEOutcomeService.update(
        outcome,
        request.data.get("name", outcome.name).strip(),
        request.data.get("weight_percentage", outcome.weight_percentage),
        request.user,
    )
    return build_project_response(PECodes.Success.PE_OUTCOME_UPDATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Delete Project Execution Outcome", tags=["Project Execution"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_project_execution_outcome(request, org_id, user_id, outcome_id):
    outcome = get_object_or_404(ProjectExecutionOutcome, id=outcome_id, is_deleted=False)
    logger.info("delete_pe_outcome id=%s", outcome_id)
    with transaction.atomic():
        data = PEOutcomeService.delete(outcome, request.user)
    return build_project_response(PECodes.Success.PE_OUTCOME_DELETED_SUCCESSFULLY, data=data)


# ── PE Sub-Outcome ────────────────────────────────────────────────────────────

@extend_schema(summary="Create Project Execution Sub-Outcome", tags=["Project Execution"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_project_execution_sub_outcome(request, org_id, user_id):
    outcome = get_object_or_404(ProjectExecutionOutcome, id=request.data.get("outcome"), is_deleted=False)
    logger.info("create_pe_sub_outcome outcome=%s", outcome.id)
    with transaction.atomic():
        data = PESubOutcomeService.create(
            org_id, outcome,
            request.data.get("name", "").strip(),
            request.data.get("weight_percentage"),
            request.user,
        )
    return build_project_response(PECodes.Success.PE_SUB_OUTCOME_CREATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Update Project Execution Sub-Outcome", tags=["Project Execution"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project_execution_sub_outcome(request, org_id, user_id, sub_outcome_id):
    sub = get_object_or_404(ProjectExecutionSubOutcome, id=sub_outcome_id, is_deleted=False)
    logger.info("update_pe_sub_outcome id=%s", sub_outcome_id)
    data = PESubOutcomeService.update(
        sub,
        request.data.get("name", sub.name).strip(),
        request.data.get("weight_percentage", sub.weight_percentage),
        request.user,
    )
    return build_project_response(PECodes.Success.PE_SUB_OUTCOME_UPDATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Delete Project Execution Sub-Outcome", tags=["Project Execution"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_project_execution_sub_outcome(request, org_id, user_id, sub_outcome_id):
    sub = get_object_or_404(ProjectExecutionSubOutcome, id=sub_outcome_id, is_deleted=False)
    logger.info("delete_pe_sub_outcome id=%s", sub_outcome_id)
    data = PESubOutcomeService.delete(sub, request.user)
    return build_project_response(PECodes.Success.PE_SUB_OUTCOME_DELETED_SUCCESSFULLY, data=data)
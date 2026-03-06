"""
pulse_app/controller/project_execution_controller.py

Thin HTTP layer — all logic lives in project_execution_service.py.
Pattern per endpoint: validate serializer → call service → return success_response
"""
import logging
from datetime import datetime

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.constants.project import PECodes, ProjectCodes
from pulse_app.model.project import Project
from pulse_app.serializers.project_execution_serializers import (
    PECategoryCreateSerializer,
    PECategoryUpdateSerializer,
    PEOutcomeCreateSerializer,
    PEOutcomeUpdateSerializer,
    PEReviewCreateSerializer,
    PEReviewUpdateSerializer,
    PESubOutcomeCreateSerializer,
    PESubOutcomeUpdateSerializer,
)
from pulse_app.service.project_execution_service import (
    PECategoryService,
    PEOutcomeService,
    PEReviewService,
    PESubOutcomeService,
)
from pulse_app.utils.exception_handler import AppException, success_response, validation_error_response
from pulse_app.utils.review_cycle_validator import validate_review_period

logger = logging.getLogger(__name__)


# ── GET ───────────────────────────────────────────────────────────────────────

@extend_schema(
    summary="Get Project Execution",
    tags=["Project Execution"],
    parameters=[
        OpenApiParameter("month", OpenApiTypes.STR, location=OpenApiParameter.QUERY),
        OpenApiParameter("year",  OpenApiTypes.INT, location=OpenApiParameter.QUERY),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_execution(request, org_id, project_id):
    now   = datetime.now()
    month = request.query_params.get("month", now.strftime("%B"))
    year  = int(request.query_params.get("year", now.year))

    project = Project.objects.filter(id=project_id, is_deleted=False).first()
    if not project:
        raise AppException(ProjectCodes.NotFound.PROJECT_NOT_FOUND)

    invalid = validate_review_period(project, month, year)
    if invalid:
        return invalid

    logger.info("get_project_execution project=%s month=%s year=%s", project_id, month, year)
    data = PEReviewService.get_execution_tree(project, org_id, month, year)
    return success_response(ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY, data=data)


# ── Review ────────────────────────────────────────────────────────────────────

@extend_schema(summary="Create / Update Project Execution Review", tags=["Project Execution"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_or_update_project_execution_review(request, org_id, user_id, project_id):
    serializer = PEReviewCreateSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    project = get_object_or_404(Project, id=project_id, is_deleted=False)
    d = serializer.validated_data

    logger.info("create_or_update_pe_review project=%s outcome=%s month=%s", project_id, d["outcome"], d["month"])
    data = PEReviewService.upsert_review(
        project,
        org_id,
        d["outcome"],
        d.get("sub_outcome"),
        d["status"],
        d["month"],
        d["year"],
        d.get("comments", ""),
        request.user,
    )
    return success_response(PECodes.Success.PE_REVIEW_CREATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Update Project Execution Review", tags=["Project Execution"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project_execution_review(request, org_id, user_id, review_id):
    serializer = PEReviewUpdateSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    d = serializer.validated_data

    logger.info("update_pe_review review=%s", review_id)
    data = PEReviewService.update_review(
        review_id,
        d["status"],
        d.get("comments", ""),
        request.user,
    )
    return success_response(PECodes.Success.PE_REVIEW_UPDATED_SUCCESSFULLY, data=data)


# ── PE Category ───────────────────────────────────────────────────────────────

@extend_schema(summary="Create Project Execution Category", tags=["Project Execution"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_project_execution_category(request, org_id, user_id):
    serializer = PECategoryCreateSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    d = serializer.validated_data
    logger.info("create_pe_category org=%s", org_id)
    data = PECategoryService.create(
        org_id,
        d["name"],
        d.get("weight_percentage"),
        request.user,
    )
    return success_response(PECodes.Success.PE_CATEGORY_CREATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Update Project Execution Category", tags=["Project Execution"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project_execution_category(request, org_id, user_id, category_id):
    serializer = PECategoryUpdateSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    d = serializer.validated_data
    logger.info("update_pe_category id=%s org=%s", category_id, org_id)
    data = PECategoryService.update(
        category_id,
        org_id,
        d["name"],
        d.get("weight_percentage"),
        request.user,
    )
    return success_response(PECodes.Success.PE_CATEGORY_UPDATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Delete Project Execution Category", tags=["Project Execution"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_project_execution_category(request, org_id, user_id, category_id):
    logger.info("delete_pe_category id=%s", category_id)
    data = PECategoryService.delete(category_id, request.user)
    return success_response(PECodes.Success.PE_CATEGORY_DELETED_SUCCESSFULLY, data=data)


# ── PE Outcome ────────────────────────────────────────────────────────────────

@extend_schema(summary="Create Project Execution Outcome", tags=["Project Execution"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_project_execution_outcome(request, org_id, user_id):
    serializer = PEOutcomeCreateSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    d = serializer.validated_data
    logger.info("create_pe_outcome category=%s", d["category"])
    data = PEOutcomeService.create(
        org_id,
        d["category"],
        d["name"],
        d.get("weight_percentage"),
        request.user,
    )
    return success_response(PECodes.Success.PE_OUTCOME_CREATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Update Project Execution Outcome", tags=["Project Execution"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project_execution_outcome(request, org_id, user_id, outcome_id):
    serializer = PEOutcomeUpdateSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    d = serializer.validated_data
    logger.info("update_pe_outcome id=%s", outcome_id)
    data = PEOutcomeService.update(
        outcome_id,
        d["name"],
        d.get("weight_percentage"),
        request.user,
    )
    return success_response(PECodes.Success.PE_OUTCOME_UPDATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Delete Project Execution Outcome", tags=["Project Execution"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_project_execution_outcome(request, org_id, user_id, outcome_id):
    logger.info("delete_pe_outcome id=%s", outcome_id)
    data = PEOutcomeService.delete(outcome_id, request.user)
    return success_response(PECodes.Success.PE_OUTCOME_DELETED_SUCCESSFULLY, data=data)


# ── PE Sub-Outcome ────────────────────────────────────────────────────────────

@extend_schema(summary="Create Project Execution Sub-Outcome", tags=["Project Execution"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_project_execution_sub_outcome(request, org_id, user_id):
    serializer = PESubOutcomeCreateSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    d = serializer.validated_data
    logger.info("create_pe_sub_outcome outcome=%s", d["outcome"])
    data = PESubOutcomeService.create(
        org_id,
        d["outcome"],
        d["name"],
        d.get("weight_percentage"),
        request.user,
    )
    return success_response(PECodes.Success.PE_SUB_OUTCOME_CREATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Update Project Execution Sub-Outcome", tags=["Project Execution"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project_execution_sub_outcome(request, org_id, user_id, sub_outcome_id):
    serializer = PESubOutcomeUpdateSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    d = serializer.validated_data
    logger.info("update_pe_sub_outcome id=%s", sub_outcome_id)
    data = PESubOutcomeService.update(
        sub_outcome_id,
        d["name"],
        d.get("weight_percentage"),
        request.user,
    )
    return success_response(PECodes.Success.PE_SUB_OUTCOME_UPDATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Delete Project Execution Sub-Outcome", tags=["Project Execution"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_project_execution_sub_outcome(request, org_id, user_id, sub_outcome_id):
    logger.info("delete_pe_sub_outcome id=%s", sub_outcome_id)
    data = PESubOutcomeService.delete(sub_outcome_id, request.user)
    return success_response(PECodes.Success.PE_SUB_OUTCOME_DELETED_SUCCESSFULLY, data=data)
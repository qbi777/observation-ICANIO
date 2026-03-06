"""
pulse_app/controller/tech_execution_controller.py

Thin HTTP layer — all logic in tech_execution_service.py.
Pattern: validate serializer → pass serializer.validated_data to service → return success_response
"""
import logging
from datetime import datetime

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.constants.project import ProjectCodes, TechCodes
from pulse_app.model.project import Project
from pulse_app.serializers.tech_execution_serializers import (
    TechCategoryCreateSerializer,
    TechCategoryUpdateSerializer,
    TechMetricCreateSerializer,
    TechMetricUpdateSerializer,
    TechReviewCreateSerializer,
    TechReviewUpdateSerializer,
)
from pulse_app.service.tech_execution_service import (
    TechCategoryService,
    TechMetricService,
    TechReviewService,
)
from pulse_app.utils.exception_handler import AppException, success_response, validation_error_response
from pulse_app.utils.review_cycle_validator import validate_review_period

logger = logging.getLogger(__name__)


# ── Category ──────────────────────────────────────────────────────────────────

@extend_schema(summary="Create Tech Execution Category", tags=["Tech Execution"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_tech_execution_master_category(request, org_id, user_id):
    serializer = TechCategoryCreateSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("create_tech_execution_master_category org=%s", org_id)
    data = TechCategoryService.create(org_id, serializer.validated_data, request.user)
    return success_response(TechCodes.Success.TECH_CATEGORY_CREATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Update Tech Execution Category", tags=["Tech Execution"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_tech_execution_master_category(request, org_id, user_id, category_id):
    serializer = TechCategoryUpdateSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("update_tech_execution_master_category id=%s", category_id)
    data = TechCategoryService.update(category_id, org_id, serializer.validated_data, request.user)
    return success_response(TechCodes.Success.TECH_CATEGORY_UPDATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Delete Tech Execution Category", tags=["Tech Execution"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_tech_execution_master_category(request, org_id, user_id, category_id):
    logger.info("delete_tech_execution_master_category id=%s", category_id)
    data = TechCategoryService.delete(category_id, request.user)
    return success_response(TechCodes.Success.TECH_CATEGORY_DELETED_SUCCESSFULLY, data=data)


# ── Metric ────────────────────────────────────────────────────────────────────

@extend_schema(summary="Create Tech Execution Metric", tags=["Tech Execution"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_tech_execution_master_metric(request, org_id, user_id):
    serializer = TechMetricCreateSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("create_tech_execution_master_metric org=%s", org_id)
    data = TechMetricService.create(org_id, serializer.validated_data, request.user)
    return success_response(TechCodes.Success.TECH_METRIC_CREATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Update Tech Execution Metric", tags=["Tech Execution"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_tech_execution_master_metric(request, org_id, user_id, metric_id):
    serializer = TechMetricUpdateSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("update_tech_execution_master_metric id=%s", metric_id)
    data = TechMetricService.update(metric_id, serializer.validated_data, request.user)
    return success_response(TechCodes.Success.TECH_METRIC_UPDATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Delete Tech Execution Metric", tags=["Tech Execution"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_tech_execution_master_metric(request, org_id, user_id, metric_id):
    logger.info("delete_tech_execution_master_metric id=%s", metric_id)
    data = TechMetricService.delete(metric_id, request.user)
    return success_response(TechCodes.Success.TECH_METRIC_DELETED_SUCCESSFULLY, data=data)


# ── Review ────────────────────────────────────────────────────────────────────

@extend_schema(summary="Create or Update Tech Execution Review", tags=["Tech Execution"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_or_update_tech_execution_review(request, org_id, user_id, project_id):
    serializer = TechReviewCreateSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    project = get_object_or_404(Project, id=project_id, is_deleted=False)
    logger.info("create_or_update_tech_execution_review project=%s", project_id)
    data = TechReviewService.upsert_review(project, org_id, serializer.validated_data, request.user)
    return success_response(TechCodes.Success.TECH_REVIEW_CREATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Update Tech Execution Review by ID", tags=["Tech Execution"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_tech_execution_project_review(request, org_id, user_id, review_id):
    serializer = TechReviewUpdateSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("update_tech_execution_project_review id=%s", review_id)
    data = TechReviewService.update_review(review_id, org_id, serializer.validated_data, request.user)
    return success_response(TechCodes.Success.TECH_REVIEW_UPDATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Delete Tech Execution Review", tags=["Tech Execution"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_tech_execution_project_review(request, org_id, user_id, review_id):
    logger.info("delete_tech_execution_project_review id=%s", review_id)
    data = TechReviewService.delete_review(review_id, request.user)
    return success_response(TechCodes.Success.TECH_REVIEW_DELETED_SUCCESSFULLY, data=data)


# ── GET ───────────────────────────────────────────────────────────────────────

@extend_schema(
    summary="Get Project Tech Execution",
    tags=["Tech Execution"],
    parameters=[
        OpenApiParameter("month", OpenApiTypes.STR, location=OpenApiParameter.QUERY),
        OpenApiParameter("year",  OpenApiTypes.INT, location=OpenApiParameter.QUERY),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_tech_execution(request, org_id, project_id):
    now   = datetime.now()
    month = request.query_params.get("month", now.strftime("%B"))
    year  = int(request.query_params.get("year", now.year))

    project = Project.objects.filter(id=project_id, is_deleted=False).first()
    if not project:
        raise AppException(ProjectCodes.NotFound.PROJECT_NOT_FOUND)

    invalid = validate_review_period(project, month, year)
    if invalid:
        return invalid

    logger.info("get_project_tech_execution project=%s month=%s year=%s", project_id, month, year)
    data = TechReviewService.get_execution_tree(project, org_id, month, year)
    return success_response(ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY, data=data)
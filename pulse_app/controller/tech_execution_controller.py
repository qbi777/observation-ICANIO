"""
pulse_app/controller/tech_execution_controller.py

Thin HTTP layer — all logic in tech_execution_service.py.
"""
import logging
from datetime import datetime

from pulse_app.constants.project import ProjectCodes, TechCodes, PECodes, DevOpsCodes

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.model.project import Project
from pulse_app.service.tech_execution_service import (
    TechCategoryService,
    TechMetricService,
    TechReviewService,
)
from pulse_app.utils.exception_handler import AppException, success_response
from pulse_app.utils.project_response import build_project_response
from pulse_app.utils.review_cycle_validator import validate_review_period

logger = logging.getLogger(__name__)


@extend_schema(summary="Create Tech Execution Category", tags=["Tech Execution"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_tech_execution_master_category(request, org_id, user_id):
    logger.info("create_tech_execution_master_category org=%s", org_id)
    data = TechCategoryService.create(org_id, request.data.get("name", "").strip(), request.user)
    return build_project_response(TechCodes.Success.TECH_CATEGORY_CREATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Update Tech Execution Category", tags=["Tech Execution"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_tech_execution_master_category(request, org_id, user_id, category_id):
    logger.info("update_tech_execution_master_category id=%s", category_id)
    data = TechCategoryService.update(
        category_id, org_id,
        request.data.get("name", "").strip(),
        request.user,
    )
    return build_project_response(TechCodes.Success.TECH_CATEGORY_UPDATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Delete Tech Execution Category", tags=["Tech Execution"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_tech_execution_master_category(request, org_id, user_id, category_id):
    logger.info("delete_tech_execution_master_category id=%s", category_id)
    data = TechCategoryService.delete(category_id, request.user)
    return build_project_response(TechCodes.Success.TECH_CATEGORY_DELETED_SUCCESSFULLY, data=data)


@extend_schema(summary="Create Tech Execution Metric", tags=["Tech Execution"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_tech_execution_master_metric(request, org_id, user_id):
    logger.info("create_tech_execution_master_metric org=%s", org_id)
    data = TechMetricService.create(
        org_id,
        request.data.get("category"),
        str(request.data.get("sub_category", "")).strip(),
        request.data.get("metric_percentage"),
        request.data.get("scoring_criteria", 5),
        request.data.get("weight_percentage"),
        request.user,
    )
    return build_project_response(TechCodes.Success.TECH_METRIC_CREATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Update Tech Execution Metric", tags=["Tech Execution"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_tech_execution_master_metric(request, org_id, user_id, metric_id):
    logger.info("update_tech_execution_master_metric id=%s", metric_id)
    from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric
    metric = get_object_or_404(TechExecutionMasterMetric, id=metric_id, is_deleted=False)
    data = TechMetricService.update(
        metric_id,
        request.data.get("sub_category", metric.sub_category).strip(),
        request.data.get("metric_percentage", metric.metric_percentage),
        request.data.get("scoring_criteria",  metric.scoring_criteria),
        request.data.get("weight_percentage",  metric.weight_percentage),
        request.user,
    )
    return build_project_response(TechCodes.Success.TECH_METRIC_UPDATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Delete Tech Execution Metric", tags=["Tech Execution"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_tech_execution_master_metric(request, org_id, user_id, metric_id):
    logger.info("delete_tech_execution_master_metric id=%s", metric_id)
    data = TechMetricService.delete(metric_id, request.user)
    return build_project_response(TechCodes.Success.TECH_METRIC_DELETED_SUCCESSFULLY, data=data)


@extend_schema(summary="Delete Tech Execution Review", tags=["Tech Execution"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_tech_execution_project_review(request, org_id, user_id, review_id):
    logger.info("delete_tech_execution_project_review id=%s", review_id)
    data = TechReviewService.delete_review(review_id, request.user)
    return build_project_response(TechCodes.Success.TECH_REVIEW_DELETED_SUCCESSFULLY, data=data)


@extend_schema(summary="Create or Update Tech Execution Review", tags=["Tech Execution"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_or_update_tech_execution_review(request, org_id, user_id, project_id):
    project = get_object_or_404(Project, id=project_id)
    logger.info("create_or_update_tech_execution_review project=%s", project_id)
    data = TechReviewService.upsert_review(
        project, org_id,
        request.data.get("master_metric"),
        request.data.get("weightage"),
        request.data.get("month"),
        request.data.get("year"),
        request.data.get("comments", ""),
        request.user,
    )
    return build_project_response(TechCodes.Success.TECH_REVIEW_CREATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Update Tech Execution Review by ID", tags=["Tech Execution"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_tech_execution_project_review(request, org_id, user_id, review_id):
    logger.info("update_tech_execution_project_review id=%s", review_id)
    from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview
    review = get_object_or_404(TechExecutionProjectReview, id=review_id, is_deleted=False)
    data = TechReviewService.update_review(
        review_id, org_id,
        request.data.get("weightage"),
        request.data.get("comments", review.comments),
        request.user,
    )
    return build_project_response(TechCodes.Success.TECH_REVIEW_UPDATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Get Project Tech Execution", tags=["Tech Execution"],
    parameters=[
        OpenApiParameter("month", OpenApiTypes.STR, location=OpenApiParameter.QUERY),
        OpenApiParameter("year",  OpenApiTypes.INT, location=OpenApiParameter.QUERY),
    ])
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
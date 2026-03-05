"""
pulse_app/controller/devops_controller.py

Thin HTTP layer — all logic in devops_service.py.
"""
import logging
from datetime import datetime

from pulse_app.constants.project import ProjectCodes, TechCodes, PECodes, DevOpsCodes

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.model.project import Project
from pulse_app.serializers.dropdown_serializers import UserNameDropdownSerializer
from pulse_app.service.devops_service import (
    get_devops_dropdown_users,
    DevOpsChecklistService,
    DevOpsReviewService,
)
from pulse_app.utils.exception_handler import AppException, success_response
from pulse_app.utils.project_response import build_project_response
from pulse_app.utils.review_cycle_validator import validate_review_period
from pulse_app.constants.user_codes import UserCodes

logger = logging.getLogger(__name__)


@extend_schema(summary="DevOps Reviewer Dropdown", tags=["DevOps"],
    parameters=[OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH)])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def devops_dropdown(request, org_id):
    logger.info("devops_dropdown org=%s", org_id)
    users = get_devops_dropdown_users(org_id)
    return success_response(UserCodes.Success.DROPDOWN_FETCHED_SUCCESSFULLY, data=UserNameDropdownSerializer(users, many=True).data)


@extend_schema(summary="Get DevOps Execution", tags=["DevOps"],
    parameters=[
        OpenApiParameter("org_id",     OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("project_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("month",      OpenApiTypes.STR,  location=OpenApiParameter.QUERY),
        OpenApiParameter("year",       OpenApiTypes.INT,  location=OpenApiParameter.QUERY),
    ])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_devops_execution(request, org_id, project_id):
    now   = datetime.now()
    month = request.query_params.get("month", now.strftime("%B"))
    year  = int(request.query_params.get("year", now.year))

    project = Project.objects.filter(id=project_id, is_deleted=False).first()
    if not project:
        raise AppException(ProjectCodes.NotFound.PROJECT_NOT_FOUND)

    invalid = validate_review_period(project, month, year)
    if invalid:
        return invalid

    logger.info("get_devops_execution project=%s month=%s year=%s", project_id, month, year)
    data = DevOpsReviewService.get_execution_tree(project, org_id, month, year)
    return success_response(ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY, data=data)


@extend_schema(summary="Create or Update DevOps Review", tags=["DevOps"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_or_update_devops_execution_review(request, org_id, user_id, project_id):
    project = get_object_or_404(Project, id=project_id)
    logger.info("create_or_update_devops_execution_review project=%s", project_id)
    data = DevOpsReviewService.upsert_review(
        project, org_id,
        request.data.get("checklist"),
        request.data.get("audit_item", "").strip(),
        request.data.get("status"),
        request.data.get("month"),
        request.data.get("year"),
        request.data.get("comment", ""),
        request.user,
    )
    return build_project_response(DevOpsCodes.Success.DEVOPS_REVIEW_CREATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Update DevOps Review", tags=["DevOps"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_devops_execution_review(request, org_id, user_id, review_id):
    from pulse_app.model.devops_models import DevOpsReview
    review = get_object_or_404(DevOpsReview, id=review_id)
    logger.info("update_devops_execution_review id=%s", review_id)
    data = DevOpsReviewService.update_review(
        review_id,
        request.data.get("status", review.status),
        request.data.get("comment", review.comment),
        request.user,
    )
    return build_project_response(DevOpsCodes.Success.DEVOPS_REVIEW_UPDATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Delete DevOps Review", tags=["DevOps"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_devops_review(request, org_id, user_id, review_id):
    logger.info("delete_devops_review id=%s", review_id)
    data = DevOpsReviewService.delete_review(review_id)
    return build_project_response(DevOpsCodes.Success.DEVOPS_REVIEW_DELETED_SUCCESSFULLY, data=data)


@extend_schema(summary="Create DevOps Checklist", tags=["DevOps"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_devops_checklist(request, org_id, user_id):
    logger.info("create_devops_checklist org=%s", org_id)
    data = DevOpsChecklistService.create(
        org_id,
        request.data.get("checklist", "").strip(),
        request.data.get("scores", 10),
        request.user,
    )
    return build_project_response(DevOpsCodes.Success.DEVOPS_CHECKLIST_CREATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Update DevOps Checklist", tags=["DevOps"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_devops_checklist(request, org_id, user_id, checklist_id):
    from pulse_app.model.devops_models import Checklist
    checklist = get_object_or_404(Checklist, id=checklist_id, is_deleted=False)
    logger.info("update_devops_checklist id=%s", checklist_id)
    data = DevOpsChecklistService.update(
        checklist_id,
        request.data.get("checklist", checklist.checklist).strip(),
        request.data.get("scores", checklist.scores),
        request.user,
    )
    return build_project_response(DevOpsCodes.Success.DEVOPS_CHECKLIST_UPDATED_SUCCESSFULLY, data=data)


@extend_schema(summary="Delete DevOps Checklist", tags=["DevOps"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_devops_checklist(request, org_id, user_id, checklist_id):
    logger.info("delete_devops_checklist id=%s", checklist_id)
    data = DevOpsChecklistService.delete(checklist_id, request.user)
    return build_project_response(DevOpsCodes.Success.DEVOPS_CHECKLIST_DELETED_SUCCESSFULLY, data=data)


@extend_schema(summary="Migrate DevOps Audit Items", tags=["DevOps"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def migrate_devops_audit_items(request):
    if request.META.get("HTTP_X_CONFIRM_DELETE", "").strip().lower() != "yes":
        raise AppException(DevOpsCodes.Validation.DEVOPS_MIGRATE_ERROR)

    from pulse_app.model.organisation import Organisation
    org = Organisation.objects.filter(is_deleted=False).first()
    if not org:
        raise AppException(ProjectCodes.NotFound.PROJECT_NOT_FOUND)

    logger.info("migrate_devops_audit_items started")
    data = DevOpsReviewService.migrate_audit_items(str(org.id))
    return success_response(ProjectCodes.Success.PROJECT_FETCHED_SUCCESSFULLY, data=data)
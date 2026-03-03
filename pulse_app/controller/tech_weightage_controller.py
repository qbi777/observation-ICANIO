"""
pulse_app/controller/tech_weightage_controller.py

Thin HTTP layer for tech weightage CRUD endpoints.
All validation errors raise AppException and are handled globally.
"""
import logging

from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.service.tech_weightage_service import (
    list_tech_weightage as service_list,
    create_tech_weightage as service_create,
    update_tech_weightage as service_update,
    delete_tech_weightage as service_delete,
)
from pulse_app.utils.exception_handler import AppException, success_response
from pulse_app.utils.project_response import build_project_response

logger = logging.getLogger(__name__)


@extend_schema(
    summary="List Tech Weightages",
    description="Get all tech weightage options for an organisation.",
    tags=["Tech Weightage"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_tech_weightage(request, org_id):
    logger.info("list_tech_weightage org=%s", org_id)
    data = service_list(org_id)
    return build_project_response("TECH-WEIGHTAGE-LIST", data=data)


@extend_schema(
    summary="Create Tech Weightage",
    description="Create a new tech weightage entry for an organisation.",
    tags=["Tech Weightage"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("user_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_tech_weightage(request, org_id, user_id):
    value = request.data.get("value")
    label = (request.data.get("label") or "").strip()

    if value is None:
        raise AppException("TECH-WEIGHTAGE-ERROR")
    if not label:
        raise AppException("TECH-WEIGHTAGE-ERROR")

    logger.info("create_tech_weightage org=%s user=%s value=%s", org_id, user_id, value)
    try:
        data = service_create(org_id, value, label, request.user)
        return build_project_response("TECH-WEIGHTAGE-001", data=data)
    except ValueError as e:
        if str(e) == "DUPLICATE":
            raise AppException("TECH-WEIGHTAGE-DUPLICATE")
        raise AppException("TECH-WEIGHTAGE-ERROR")


@extend_schema(
    summary="Update Tech Weightage",
    description="Update the label of an existing tech weightage entry.",
    tags=["Tech Weightage"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("user_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("weightage_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_tech_weightage(request, org_id, user_id, weightage_id):
    label = (request.data.get("label") or "").strip()
    if not label:
        raise AppException("TECH-WEIGHTAGE-ERROR")

    logger.info("update_tech_weightage id=%s org=%s user=%s", weightage_id, org_id, user_id)
    data = service_update(weightage_id, org_id, label, request.user)
    return build_project_response("TECH-WEIGHTAGE-002", data=data)


@extend_schema(
    summary="Delete Tech Weightage",
    description="Delete a tech weightage entry.",
    tags=["Tech Weightage"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("user_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("weightage_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_tech_weightage(request, org_id, user_id, weightage_id):
    logger.info("delete_tech_weightage id=%s org=%s user=%s", weightage_id, org_id, user_id)
    id_str = service_delete(weightage_id, org_id, request.user)
    return build_project_response("TECH-WEIGHTAGE-003", data={"id": id_str})

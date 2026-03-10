"""
pulse_app/controller/tech_weightage_controller.py

Thin HTTP layer for tech weightage CRUD endpoints.
Pattern: validate serializer → pass serializer.validated_data to service → return success_response
"""
import logging

from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.constants.project import TechCodes
from pulse_app.serializers.tech_weightage_serializers import (
    TechWeightageCreateSerializer,
    TechWeightageUpdateSerializer,
)
from pulse_app.service.tech_weightage_service import (
    list_tech_weightage  as service_list,
    create_tech_weightage as service_create,
    update_tech_weightage as service_update,
    delete_tech_weightage as service_delete,
)
from pulse_app.utils.exception_handler import success_response, validation_error_response

logger = logging.getLogger(__name__)


@extend_schema(
    summary="List Tech Weightages",
    tags=["Tech Weightage"],
    parameters=[OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH)],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_tech_weightage(request, org_id):
    logger.info("list_tech_weightage org=%s", org_id)
    return success_response(
        TechCodes.Success.TECH_WEIGHTAGE_FETCHED_SUCCESSFULLY,
        data=service_list(org_id),
    )


@extend_schema(
    summary="Create Tech Weightage",
    tags=["Tech Weightage"],
    parameters=[
        OpenApiParameter("org_id",  OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("user_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_tech_weightage(request, org_id, user_id):
    serializer = TechWeightageCreateSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("create_tech_weightage org=%s", org_id)
    data = service_create(org_id, serializer.validated_data, request.user)
    return success_response(TechCodes.Success.TECH_WEIGHTAGE_CREATED_SUCCESSFULLY, data=data)


@extend_schema(
    summary="Update Tech Weightage",
    tags=["Tech Weightage"],
    parameters=[
        OpenApiParameter("org_id",       OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("user_id",      OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("weightage_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_tech_weightage(request, org_id, user_id, weightage_id):
    serializer = TechWeightageUpdateSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("update_tech_weightage id=%s", weightage_id)
    data = service_update(weightage_id, org_id, serializer.validated_data, request.user)
    return success_response(TechCodes.Success.TECH_WEIGHTAGE_UPDATED_SUCCESSFULLY, data=data)


@extend_schema(
    summary="Delete Tech Weightage",
    tags=["Tech Weightage"],
    parameters=[
        OpenApiParameter("org_id",       OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("user_id",      OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("weightage_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_tech_weightage(request, org_id, user_id, weightage_id):
    logger.info("delete_tech_weightage id=%s", weightage_id)
    data = service_delete(weightage_id, org_id, request.user)
    return success_response(TechCodes.Success.TECH_WEIGHTAGE_DELETED_SUCCESSFULLY, data={"id": data})
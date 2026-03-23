# pulse_app/controller/resource_allocation_controller.py

import logging
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.service.resource_allocation_service import ResourceAllocationService
from pulse_app.serializers.resource_allocation_serializer import (
    SaveAllocationSerializer,
    ExtendAllocationSerializer,
)
from pulse_app.constants.resource_allocation_codes import ResourceAllocationCodes
from pulse_app.utils.exception_handler import (
    success_response,
    validation_error_response,
    AppException,
)
from pulse_app.model.user import User

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────
# ENDPOINT 1: GET
# ─────────────────────────────────────────────────────────────

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_project_resource_allocation_detail(request, org_id, project_id):

    result = ResourceAllocationService.get_project_allocation_overview(
        project_id=str(project_id),
        org_id=str(org_id),
    )
    if not result.get('ok'):
       raise AppException(result['code'])

    return success_response(
          ResourceAllocationCodes.Success.FETCHED,
       data=result['data'],
    )
# ─────────────────────────────────────────────────────────────
# ENDPOINT 2: POST
# ─────────────────────────────────────────────────────────────

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def save_resource_allocation(request, org_id, project_id, user_id):

        # ── Step 1: Serializer validation ─────────────────────
        serializer = SaveAllocationSerializer(
            data=request.data,
            context={'request': request},
        )
        if not serializer.is_valid():
            return validation_error_response(serializer.errors)

        # ── Step 2: performed_by ───────────────────────────────
        performed_by = User.objects.filter(
            id=str(user_id),
            is_active=True,
            is_deleted=False,
        ).first()

        # ── Step 3: Service ────────────────────────────────────
        result = ResourceAllocationService.save_bulk_allocation(
            project_id=str(project_id),
            org_id=str(org_id),
            allocations=serializer.validated_data['allocations'],
            performed_by=performed_by,
        )
        if not result.get('ok'):
            raise AppException(result['code'])

        return success_response(
            ResourceAllocationCodes.Success.ALLOCATION_SAVED,
            data={'warnings': result.get('warnings', [])},
        )

# ENDPOINT 3: PATCH

@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def extend_resource_allocation(request, org_id, project_id, user_id):

        # ── Step 1: Serializer validation ─────────────────────
        serializer = ExtendAllocationSerializer(
            data=request.data,
            context={'request': request},
        )
        if not serializer.is_valid():
            return validation_error_response(serializer.errors)

        # ── Step 2: performed_by ───────────────────────────────
        performed_by = User.objects.filter(
            id=str(user_id),
            is_active=True,
            is_deleted=False,
        ).first()

        # ── Step 3: Service ────────────────────────────────────
        result = ResourceAllocationService.extend_allocation(
            project_id=str(project_id),
            org_id=str(org_id),
            extensions=serializer.validated_data['extensions'],
            performed_by=performed_by,
        )
        if not result.get('ok'):
          raise AppException(result['code'])

        return success_response(
            ResourceAllocationCodes.Success.EXTENSION_SAVED,
            data=result['data'],
        )

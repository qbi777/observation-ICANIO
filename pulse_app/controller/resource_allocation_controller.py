# pulse_app/controller/resource_allocation_controller.py

import logging
from django.conf import settings

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

from pulse_app.service.resource_allocation_service import ResourceAllocationService
from pulse_app.serializers.resource_allocation_serializer import (
    SaveAllocationSerializer,
    ExtendAllocationSerializer,
)
from pulse_app.constants.resource_allocation_codes import ResourceAllocationCodes
from pulse_app.model.user import User

logger = logging.getLogger(__name__)


# ── Helper: fetch message ─────────────────────────────────────
def _msg(code):
    return settings.ALL_MESSAGES.get(code, {
        'httpStatus': 500,
        'type':       'ERROR',
        'message':    'Unknown error occurred.',
    })


# ── Helper: service error → HTTP response ────────────────────
def _service_error_response(result):
    code = result.get('code', '')
    msg  = _msg(code)

    response_body = {
        'status':  False,
        'message': msg.get('message', 'Error occurred.'),
        'data':    None,
    }

    if code == ResourceAllocationCodes.Validation.EXTENSION_TOO_EARLY:
        response_body['allowed_from'] = result.get('allowed_from')

    if code == ResourceAllocationCodes.Validation.EXTENSION_START_INVALID:
        response_body['current_end_date'] = result.get('end_date')

    if code == ResourceAllocationCodes.NotFound.ASSIGNMENT_NOT_FOUND:
        response_body['assignment_id'] = result.get('assignment_id')

    return Response(response_body, status=msg.get('httpStatus', 400))


# ─────────────────────────────────────────────────────────────
# ENDPOINT 1: GET
# ─────────────────────────────────────────────────────────────

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_project_resource_allocation_detail(request, org_id, project_id):
    try:
        result = ResourceAllocationService.get_project_allocation_overview(
            project_id=str(project_id),
            org_id=str(org_id),
        )

        if not result.get('ok'):
            return _service_error_response(result)

        return Response(
            {
                'status':  'success',
                'message': _msg(ResourceAllocationCodes.Success.FETCHED).get('message'),
                'data':    result['data'],
            },
            status=status.HTTP_200_OK,
        )

    except Exception as exc:
        logger.exception('get_project_resource_allocation_detail failed')
        return Response(
            {
                'status':  'error',
                'message': str(exc),
                'data':    None,
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


# ─────────────────────────────────────────────────────────────
# ENDPOINT 2: POST
# ─────────────────────────────────────────────────────────────

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def save_resource_allocation(request, org_id, project_id, user_id):
    try:

        # ── Step 1: Serializer validation ─────────────────────
        serializer = SaveAllocationSerializer(
            data=request.data,
            context={'request': request},
        )
        if not serializer.is_valid():
            return Response(
                {
                    'status':  False,
                    'message': 'Validation failed.',
                    'errors':  serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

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
            return _service_error_response(result)

        # ── Step 4: Success ────────────────────────────────────
        return Response(
            {
                'status':   True,
                'message':  _msg(ResourceAllocationCodes.Success.ALLOCATION_SAVED).get('message'),
                'warnings': result.get('warnings', []),
            },
            status=status.HTTP_201_CREATED,
        )

    except Exception as exc:
        logger.exception('save_resource_allocation failed')
        return Response(
            {'status': False, 'message': str(exc), 'errors': {}},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


# ─────────────────────────────────────────────────────────────
# ENDPOINT 3: PATCH
# ─────────────────────────────────────────────────────────────

@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def extend_resource_allocation(request, org_id, project_id, user_id):
    try:

        # ── Step 1: Serializer validation ─────────────────────
        serializer = ExtendAllocationSerializer(
            data=request.data,
            context={'request': request},
        )
        if not serializer.is_valid():
            return Response(
                {
                    'status':  False,
                    'message': 'Validation failed.',
                    'errors':  serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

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
            return _service_error_response(result)

        # ── Step 4: Success ────────────────────────────────────
        return Response(
            {
                'status':  True,
                'message': _msg(ResourceAllocationCodes.Success.EXTENSION_SAVED).get('message'),
                'data':    result['data'],
            },
            status=status.HTTP_200_OK,
        )

    except Exception as exc:
        logger.exception('extend_resource_allocation failed')
        return Response(
            {'status': False, 'message': str(exc), 'data': None},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
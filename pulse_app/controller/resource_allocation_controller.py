# pulse_app/controller/resource_allocation_controller.py

import logging

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

from pulse_app.service.resource_allocation_service import ResourceAllocationService
from pulse_app.model.user import User

logger = logging.getLogger(__name__)

# ENDPOINT 1: GET PROJECT OVERVIEW

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_project_resource_allocation_detail(request, org_id, project_id):

    try:
        overview = ResourceAllocationService.get_project_allocation_overview(
            project_id=str(project_id),
            org_id=str(org_id),
        )

        if overview is None:
            return Response(
                {
                    'status': False,
                    'message': 'Project not found or delivery manager not assigned.',
                    'data': [],
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        is_fixed = overview.pop('is_fixed', False)

        # FIXED — empty data
        if is_fixed:
            return Response(
                {
                    'status': True,
                    'message': 'Resources fetched successfully.',
                    'data': [],
                },
                status=status.HTTP_200_OK,
            )

        # TM / Non-FIXED — full response
        return Response(
            {
                'status': True,
                'message': 'Resources fetched successfully.',
                'data': overview,
            },
            status=status.HTTP_200_OK,
        )

    except Exception as exc:
        logger.exception('get_project_resource_allocation_detail failed')
        return Response(
            {
                'status': False,
                'message': str(exc),
                'data': [],
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

# ENDPOINT 2: SAVE BULK ALLOCATION (POST)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def save_resource_allocation(request, org_id, project_id, user_id):

    allocations = request.data.get('allocations')

    # ── Validate allocations list ──
    if not allocations or not isinstance(allocations, list) or len(allocations) == 0:
        return Response(
            {
                'status': False,
                'message': 'allocations is required and must be a non-empty list.',
                'data': [],
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    for idx, item in enumerate(allocations):

        if not item.get('designation_id'):
            return Response(
                {
                    'status': False,
                    'message': f'designation_id is required in allocations[{idx}].',
                    'data': [],
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        users = item.get('users')
        if not users or not isinstance(users, list) or len(users) == 0:
            return Response(
                {
                    'status': False,
                    'message': f'users is required and must be a non-empty list in allocations[{idx}].',
                    'data': [],
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        for uidx, user_item in enumerate(users):
            if not user_item.get('id'):
                return Response(
                    {
                        'status': False,
                        'message': f'user id is required in allocations[{idx}].users[{uidx}].',
                        'data': [],
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            allocated_dates = user_item.get('allocated_dates')
            if not allocated_dates or not isinstance(allocated_dates, list) or len(allocated_dates) == 0:
                return Response(
                    {
                        'status': False,
                        'message': f'allocated_dates is required in allocations[{idx}].users[{uidx}].',
                        'data': [],
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            for didx, date_entry in enumerate(allocated_dates):
                if not date_entry.get('start_date') or not date_entry.get('end_date'):
                    return Response(
                        {
                            'status': False,
                            'message': f'start_date and end_date are required in allocations[{idx}].users[{uidx}].allocated_dates[{didx}].',
                            'data': [],
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

    # Get performed_by
    performed_by = User.objects.filter(
        id=str(user_id),
        is_active=True,
        is_deleted=False,
    ).first()

    try:
        result = ResourceAllocationService.save_bulk_allocation(
            project_id=str(project_id),
            org_id=str(org_id),
            allocations=allocations,
            performed_by=performed_by,
        )

        http_status = status.HTTP_200_OK if result['status'] else status.HTTP_400_BAD_REQUEST
        return Response(result, status=http_status)

    except Exception as exc:
        logger.exception('save_resource_allocation failed')
        return Response(
            {
                'status': False,
                'message': str(exc),
                'data': [],
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )



# ENDPOINT 3: EXTEND ALLOCATION (PATCH)

@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def extend_resource_allocation(request, org_id, project_id, user_id):

    extensions = request.data.get('extensions')

    # ── Validate extensions list ──
    if not extensions or not isinstance(extensions, list) or len(extensions) == 0:
        return Response(
            {
                'status': False,
                'message': 'extensions is required and must be a non-empty list.',
                'data': [],
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    for idx, item in enumerate(extensions):
        if not item.get('assignment_id'):
            return Response(
                {
                    'status': False,
                    'message': f'assignment_id is required in extensions[{idx}].',
                    'data': [],
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not item.get('start_date'):
            return Response(
                {
                    'status': False,
                    'message': f'start_date is required in extensions[{idx}].',
                    'data': [],
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not item.get('end_date'):
            return Response(
                {
                    'status': False,
                    'message': f'end_date is required in extensions[{idx}].',
                    'data': [],
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

    # ── Get performed_by ──
    performed_by = User.objects.filter(
        id=str(user_id),
        is_active=True,
        is_deleted=False,
    ).first()

    try:
        result = ResourceAllocationService.extend_allocation(
            project_id=str(project_id),
            org_id=str(org_id),
            extensions=extensions,
            performed_by=performed_by,
        )

        http_status = status.HTTP_200_OK if result['status'] else status.HTTP_400_BAD_REQUEST
        return Response(result, status=http_status)

    except Exception as exc:
        logger.exception('extend_resource_allocation failed')
        return Response(
            {
                'status': False,
                'message': str(exc),
                'data': [],
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
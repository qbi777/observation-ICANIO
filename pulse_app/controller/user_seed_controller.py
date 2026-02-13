# pulse_app/controller/user_seed_controller.py
"""
User Seed Controller for managing API endpoints related to user seeding
"""
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status
from pulse_app.service.user_seed_service import UserSeedService
from pulse_app.utils.verification import verify_secret_key
import logging

logger = logging.getLogger(__name__)


@api_view(['POST'])
@permission_classes([AllowAny])
def seed_delivery_managers(request):
    """
    Seed Delivery Manager users from CSV file into the database

    This endpoint loads delivery manager users from delivery_manager.csv
    and inserts them into the users table with proper mappings:
    - role_id: Maps to "Delivery Manager" role from roles table
    - organization_id: Maps to organization from organisations table
    - reporting_to: Maps to Admin user_id from users table

    Headers Required:
        X-Seed-Key: The internal seed secret key for authentication

    Request Body (optional):
        {
            "organization_id": "uuid-string"
        }

    Returns:
        Response: JSON containing seeding operation details and status
    """
    try:
        # Verify secret key
        is_valid, error_response = verify_secret_key(request)
        if not is_valid:
            return error_response

        # Get organization_id from request body (optional)
        organization_id = request.data.get('organization_id', None)

        logger.info(f"Starting Delivery Manager seeding for organization: {organization_id or 'default'}")

        # Perform seeding operation
        result = UserSeedService.seed_delivery_managers(
            organization_id=organization_id
        )

        if result['success']:
            logger.info(f"Delivery Manager seeding completed successfully: {result}")
            return Response(
                {
                    'success': True,
                    'message': 'Delivery Manager seeding completed successfully',
                    'data': result
                },
                status=status.HTTP_200_OK
            )
        else:
            logger.warning(f"Delivery Manager seeding failed: {result}")
            return Response(
                {
                    'success': False,
                    'message': 'Delivery Manager seeding failed',
                    'data': result
                },
                status=status.HTTP_400_BAD_REQUEST
            )

    except Exception as e:
        logger.error(f"Error in seed_delivery_managers endpoint: {str(e)}")
        return Response(
            {
                'success': False,
                'message': 'Error during delivery manager seeding',
                'error': str(e)
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
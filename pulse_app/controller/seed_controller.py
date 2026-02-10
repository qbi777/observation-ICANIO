"""
Seed Controller for managing API endpoints related to data seeding
"""
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status
from pulse_app.service.seed_service import SeedService
from pulse_app.utils.verification import verify_secret_key
import logging

logger = logging.getLogger(__name__)


@api_view(['POST'])
@permission_classes([AllowAny])
def seed_master_data(request):
    """
    Seed master data from CSV files into the database
    
    This endpoint loads designation roles, roles, and intern designation roles
    from CSV files and inserts them into their corresponding database tables.
    
    Headers Required:
        X-Seed-Key: The internal seed secret key for authentication
        
    Returns:
        Response: JSON containing seeding operation details and status
        
    Status Codes:
        200: Successfully seeded data
        401: Missing authentication header
        403: Invalid authentication key
        500: Internal server error
    """
    try:
        # Verify secret key
        is_valid, error_response = verify_secret_key(request)
        if not is_valid:
            return error_response
        
        # Perform seeding operation
        result = SeedService.seed_all_data()
        
        if result['success']:
            logger.info(f"Data seeding completed successfully: {result['details']}")
            return Response(
                {
                    'success': True,
                    'message': result['message'],
                    'data': result['details']
                },
                status=status.HTTP_200_OK
            )
        else:
            logger.warning(f"Data seeding completed with errors: {result['details']}")
            return Response(
                {
                    'success': False,
                    'message': result['message'],
                    'data': result['details']
                },
                status=status.HTTP_207_MULTI_STATUS  # Partial success
            )
            
    except Exception as e:
        logger.error(f"Error in seed_master_data endpoint: {str(e)}")
        return Response(
            {
                'success': False,
                'message': 'Error during data seeding',
                'error': str(e)
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

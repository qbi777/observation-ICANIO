# pulse_app/controller/employee_seed_controller.py
"""
Employee Seed Controller for managing API endpoints related to employee seeding
"""
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status
from pulse_app.service.employee_seed_service import EmployeeSeedService
from pulse_app.utils.verification import verify_secret_key
import logging

logger = logging.getLogger(__name__)


@api_view(['POST'])
@permission_classes([AllowAny])
def seed_employees(request):
    """
    Seed Employee users from CSV file into the database

    This endpoint loads employee users from employee.csv
    and inserts them into the users table with proper ID mappings:
    - role_id: Maps to "Employee" role from roles table
    - organization_id: Maps to organization from organisations table
    - reporting_to: Maps to Delivery Manager user_id from users table (by first name)
    - designation_id: Maps via PersonalProfile to designation from designations table
    - department_id: Maps via PersonalProfile to department from departments table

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

        logger.info(f"Starting Employee seeding for organization: {organization_id or 'default'}")

        # Perform seeding operation
        result = EmployeeSeedService.seed_employees(
            organization_id=organization_id
        )

        if result['success']:
            logger.info(f"Employee seeding completed successfully: {result}")
            return Response(
                {
                    'success': True,
                    'message': 'Employee seeding completed successfully',
                    'data': result
                },
                status=status.HTTP_200_OK
            )
        else:
            logger.warning(f"Employee seeding failed: {result}")
            return Response(
                {
                    'success': False,
                    'message': 'Employee seeding failed',
                    'data': result
                },
                status=status.HTTP_400_BAD_REQUEST
            )

    except Exception as e:
        logger.error(f"Error in seed_employees endpoint: {str(e)}")
        return Response(
            {
                'success': False,
                'message': 'Error during employee seeding',
                'error': str(e)
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
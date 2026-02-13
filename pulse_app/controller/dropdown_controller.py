#pulse_app/controller/dropdown_controller.py
from rest_framework.decorators import api_view,permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.views.decorators.csrf import csrf_exempt

import json

from pulse_app.serializers.dropdown_serializers import SimpleDropdownSerializer


def home(request):
    return Response({
        "Welcome"
    })

from django.http import JsonResponse
from pulse_app.service.dropdown_service import get_project_type_dropdown_service

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_project_type_dropdown(request, org_id):
    """
    API to get project types dropdown data by organisation
    """
    if request.method == "GET":
        data = get_project_type_dropdown_service(org_id)

        serializer = SimpleDropdownSerializer(data, many=True)

        return JsonResponse({
            "status": True,
            "message": "Project types fetched successfully",
            "data": serializer.data
        }, status=200)

    return JsonResponse({
        "status": False,
        "message": "Invalid request method"
    }, status=405)


from pulse_app.service.dropdown_service import get_client_dropdown_service

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_client_dropdown(request, org_id):
    """
    API to get clients dropdown data (org scoped)
    """
    if request.method == "GET":
        data = get_client_dropdown_service(org_id)

        serializer = SimpleDropdownSerializer(data, many=True)

        return JsonResponse({
            "status": True,
            "message": "Clients fetched successfully",
            "data": serializer.data
        }, status=200)

    return JsonResponse({
        "status": False,
        "message": "Invalid request method"
    }, status=405)


from pulse_app.service.dropdown_service import get_delivery_manager_dropdown_service

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_delivery_manager_dropdown(request, org_id):
    """
    API to get delivery manager dropdown data (org scoped)
    """
    if request.method == "GET":
        data = get_delivery_manager_dropdown_service(org_id)

        serializer = SimpleDropdownSerializer(data, many=True)

        return JsonResponse({
            "status": True,
            "message": "Delivery managers fetched successfully",
            "data": serializer.data
        }, status=200)

    return JsonResponse({
        "status": False,
        "message": "Invalid request method"
    }, status=405)



from pulse_app.service.dropdown_service import get_designation_dropdown_service

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_designation_dropdown(request):
    """
    API to get designation dropdown data
    """
    if request.method == "GET":
        data = get_designation_dropdown_service()

        serializer = SimpleDropdownSerializer(data, many=True)

        return JsonResponse({
            "status": True,
            "message": "Designations fetched successfully",
            "data": serializer.data
        }, status=200)

    return JsonResponse({
        "status": False,
        "message": "Invalid request method"
    }, status=405)

from pulse_app.service.dropdown_service import get_project_status_dropdown_service
from pulse_app.serializers.dropdown_serializers import SimpleDropdownSerializer

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_project_status_dropdown(request):
    """
    API to get project status dropdown data
    """
    if request.method == "GET":
        data = get_project_status_dropdown_service()

        serializer = SimpleDropdownSerializer(data, many=True)

        return JsonResponse({
            "status": True,
            "message": "Project status fetched successfully",
            "data": serializer.data
        }, status=200)

    return JsonResponse({
        "status": False,
        "message": "Invalid request method"
    }, status=405)

from django.http import JsonResponse
from pulse_app.service.dropdown_service import get_project_dropdown_service
from pulse_app.serializers.project_dropdown_serializer import SimpleDropdownSerializer


def get_project_dropdown(request, organisation_id):
    """
    API to get projects dropdown for an organisation
    """
    if request.method == "GET":
        data = get_project_dropdown_service(organisation_id)

        serializer = SimpleDropdownSerializer(data, many=True)

        return JsonResponse({
            "status": True,
            "message": "Projects fetched successfully",
            "data": serializer.data
        }, status=200)

    return JsonResponse({
        "status": False,
        "message": "Invalid request method"
    }, status=405)


# pulse_app/controller/dropdown_controller.py

# ... your existing imports ...

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from pulse_app.service.dropdown_service import (
    get_project_type_dropdown_service,
    get_client_dropdown_service,
    get_delivery_manager_dropdown_service,
    get_designation_dropdown_service,
    get_project_status_dropdown_service,
    get_project_dropdown_service,
    get_currency_dropdown_service ,
)
import logging

logger = logging.getLogger(__name__)


# ... your existing dropdown functions ...


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_currency_dropdown(request):
    """
    Get all currencies for dropdown

    Returns:
        Response: List of currencies with id and symbol

    Example Response:
        {
            "success": true,
            "message": "Currencies fetched successfully",
            "data": [
                {"id": "abc-123...", "symbol": "$"},
                {"id": "def-456...", "symbol": "₹"},
                {"id": "ghi-789...", "symbol": "€"}
            ]
        }
    """
    try:
        currencies = get_currency_dropdown_service()

        return Response(
            {
                'success': True,
                'message': 'Currencies fetched successfully',
                'data': currencies
            },
            status=status.HTTP_200_OK
        )
    except Exception as e:
        logger.error(f"Error fetching currencies: {str(e)}")
        return Response(
            {
                'success': False,
                'message': 'Error fetching currencies',
                'error': str(e)
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

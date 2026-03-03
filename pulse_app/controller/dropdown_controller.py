"""
pulse_app/controller/dropdown_controller.py

Thin HTTP layer for all dropdown/lookup endpoints.
All errors propagate via AppException to custom_exception_handler.
"""
import logging

from django.http import JsonResponse
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.serializers.dropdown_serializers import SimpleDropdownSerializer
from pulse_app.service.dropdown_service import (
    get_project_type_dropdown_service,
    get_client_dropdown_service,
    get_delivery_manager_dropdown_service,
    get_designation_dropdown_service,
    get_project_status_dropdown_service,
    get_currency_dropdown_service,
)
from pulse_app.utils.exception_handler import success_response

logger = logging.getLogger(__name__)
from pulse_app.serializers.user_serializer import (
    PersonalProfileCreateSerializer,
    ReportingToDropdownSerializer
    )
from pulse_app.utils.exception_handler import (
    AppException,
    success_response,
    error_response,
    validation_error_response,
    api_response,
)
from pulse_app.service.user_service import invite_user, verify_activation, set_password

# ── Home ──────────────────────────────────────────────────────────────────────

def home(request):
    return JsonResponse({"success": True, "message": "Pulse API is running."})


# ── Project Type Dropdown ─────────────────────────────────────────────────────

@extend_schema(
    summary="Project Types Dropdown",
    description="Get all project types for an organisation.",
    tags=["Dropdown"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_type_dropdown(request, org_id):
    logger.info("get_project_type_dropdown org=%s", org_id)
    data = get_project_type_dropdown_service(org_id)
    serializer = SimpleDropdownSerializer(data, many=True)
    return success_response("PROJECT-DROPDOWN-001", data=serializer.data)


# ── Client Dropdown ───────────────────────────────────────────────────────────

@extend_schema(
    summary="Clients Dropdown",
    description="Get all clients for an organisation.",
    tags=["Dropdown"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_client_dropdown(request, org_id):
    logger.info("get_client_dropdown org=%s", org_id)
    data = get_client_dropdown_service(org_id)
    serializer = SimpleDropdownSerializer(data, many=True)
    return success_response("CLIENT-DROPDOWN-001", data=serializer.data)


# ── Delivery Manager Dropdown ─────────────────────────────────────────────────

@extend_schema(
    summary="Delivery Managers Dropdown",
    description="Get all delivery managers for an organisation.",
    tags=["Dropdown"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_delivery_manager_dropdown(request, org_id):
    logger.info("get_delivery_manager_dropdown org=%s", org_id)
    data = get_delivery_manager_dropdown_service(org_id)
    serializer = SimpleDropdownSerializer(data, many=True)
    return success_response("USER-DROPDOWN-001", data=serializer.data)


# ── Designation Dropdown ──────────────────────────────────────────────────────

@extend_schema(
    summary="Designations Dropdown",
    description="Get all designations (global, not org-scoped).",
    tags=["Dropdown"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_designation_dropdown(request):
    logger.info("get_designation_dropdown called")
    data = get_designation_dropdown_service()
    serializer = SimpleDropdownSerializer(data, many=True)
    return success_response("USER-DROPDOWN-001", data=serializer.data)


# ── Project Status Dropdown ───────────────────────────────────────────────────

@extend_schema(
    summary="Project Status Dropdown",
    description="Get all project status options.",
    tags=["Dropdown"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_status_dropdown(request):
    logger.info("get_project_status_dropdown called")
    data = get_project_status_dropdown_service()
    serializer = SimpleDropdownSerializer(data, many=True)
    return success_response("PROJECT-DROPDOWN-001", data=serializer.data)


# ── Currency Dropdown ─────────────────────────────────────────────────────────

@extend_schema(
    summary="Currencies Dropdown",
    description="Get all currencies available in the system.",
    tags=["Dropdown"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_currency_dropdown(request):
    logger.info("get_currency_dropdown called")
    currencies = get_currency_dropdown_service()
    return success_response("PROJECT-DROPDOWN-001", data=currencies)




# ═══════════════════════════════════════════════════════════════
#  USER PROFILE — PERSONAL / EDUCATION / DROPDOWN
# ═══════════════════════════════════════════════════════════════

from pulse_app.serializers.user_serializer import DepartmentDesignationSerializer
from pulse_app.service.user_profile_service import UserProfileService

@extend_schema(
    summary="Departments & Designations Dropdown",
    description="Get all departments with their designations for an organisation.",
    tags=["Dropdown"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dept_desig(request, org_id):
    departments = UserProfileService.get_departments_designations(org_id)
    serializer = DepartmentDesignationSerializer(departments, many=True, context={"org_id": org_id})
    return success_response("USER-002", data=serializer.data)




@extend_schema(
    summary="Reporting-To Dropdown",
    description="Get list of users that can be set as reporting manager.",
    tags=["Dropdown"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def reporting_to(request, org_id):
    users = UserProfileService.get_reporting_to_users(org_id)
    serializer = ReportingToDropdownSerializer(users, many=True)
    return success_response("USER-002", data=serializer.data)


@extend_schema(
    summary="Universities Dropdown",
    description="Get all universities for education profile.",
    tags=["Dropdown"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def university_dropdown(request):
    logger.info("university_dropdown called by user=%s", request.user.id)
    universities = UserProfileService.get_universities()
    return success_response("UNIV-001", data=universities)


@extend_schema(
    summary="Degrees Dropdown",
    description="Get all degree options for education profile.",
    tags=["Dropdown"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def degree_dropdown(request):
    logger.info("degree_dropdown called by user=%s", request.user.id)
    degrees = UserProfileService.get_degrees()
    return success_response("DEGREE-001", data=degrees)

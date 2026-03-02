"""
User controller: HTTP only — validate request, call service, return response.
"""
import logging

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from django.conf import settings

from pulse_app.serializers.user_serializer import (
    PersonalProfileCreateSerializer,
    DepartmentDesignationSerializer,
    ReportingToDropdownSerializer,
    EducationProfileSerializer,
    VerifyActivationSerializer,
    SetPasswordSerializer,
)
from pulse_app.serializers.user_request_serializers import (
    ListUsersRequestSerializer,
    SeedRequestSerializer,
)
from pulse_app.service.user_service import invite_user, verify_activation, set_password
from pulse_app.service.user_profile_service import UserProfileService
from pulse_app.service.user_seed_service import UserSeedService
from pulse_app.service.employee_seed_service import EmployeeSeedService
from pulse_app.utils.verification import verify_secret_key
from pulse_app.utils.exception_handler import success_response, error_response

logger = logging.getLogger(__name__)

VALIDATION_FAILED = "Validation failed"


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_personal_profile(request, org_id):
    serializer = PersonalProfileCreateSerializer(
        data=request.data, context={"request": request, "org_id": org_id}
    )
    if not serializer.is_valid():
        return Response(
            {"success": False, "message": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        user, profile, org_name = UserProfileService.create_personal_profile(
            org_id, serializer.validated_data, request.user
        )
        invite_user(user, org_name)
        return Response(
            {
                "success": True,
                "message": "Personal profile created successfully",
                "data": {
                    "user_id": str(user.id),
                    "profile_id": str(profile.id),
                    "name": f"{user.first_name} {user.last_name}",
                    "email": user.email,
                },
            },
            status=status.HTTP_201_CREATED,
        )
    except ValueError as e:
        return Response(
            {"success": False, "message": str(e)},
            status=status.HTTP_400_BAD_REQUEST,
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dept_desig(request, org_id):
    departments = UserProfileService.get_departments_designations(org_id)
    serializer = DepartmentDesignationSerializer(
        departments, many=True, context={"org_id": org_id}
    )
    return Response(
        {"success": True, "message": "Dept with designations fetched successfully", "data": serializer.data},
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def reporting_to(request, org_id):
    users = UserProfileService.get_reporting_to_users(org_id)
    serializer = ReportingToDropdownSerializer(users, many=True)
    return Response(
        {"success": True, "message": "Reporting users fetched successfully", "data": serializer.data},
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def university_dropdown(request):
    try:
        universities = UserProfileService.get_universities()
        msg = settings.SUCCESS_MESSAGES.get("UNIV-001", {"message": "Success", "httpStatus": 200})
        return Response(
            {"success": True, "message": msg.get("message", "Success"), "data": universities},
            status=msg.get("httpStatus", status.HTTP_200_OK),
        )
    except Exception as e:
        logger.exception("Error in university_dropdown API")
        return Response(
            {"success": False, "message": str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def degree_dropdown(request):
    try:
        degrees = UserProfileService.get_degrees()
        msg = settings.SUCCESS_MESSAGES.get("DEGREE-001", {"message": "Success", "httpStatus": 200})
        return Response(
            {"success": True, "message": msg.get("message", "Success"), "data": degrees},
            status=msg.get("httpStatus", status.HTTP_200_OK),
        )
    except Exception as e:
        logger.exception("Error in degree_dropdown API")
        return Response(
            {"success": False, "message": str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_education_profile(request, org_id):
    serializer = EducationProfileSerializer(data=request.data)
    if not serializer.is_valid():
        return error_response("EDU-002", serializer.errors)
    user_id = request.data.get("user_id")
    if not user_id:
        return error_response("EDU-002", "user_id required")
    try:
        data = UserProfileService.create_education_profile(
            user_id, serializer.validated_data, request.user
        )
        return success_response("EDU-001", data)
    except Exception as e:
        logger.exception("Error in creating educational_profile API")
        return error_response("EDU-003", str(e))


@api_view(["POST"])
@permission_classes([AllowAny])
def verify_activation_api(request):
    serializer = VerifyActivationSerializer(data=request.data)
    if not serializer.is_valid():
        return error_response("AUTH-001", serializer.errors)
    data = verify_activation(
        serializer.validated_data["uid"],
        serializer.validated_data["token"],
    )
    return success_response("AUTH-030", data)


@api_view(["POST"])
@permission_classes([AllowAny])
def set_password_api(request):
    serializer = SetPasswordSerializer(data=request.data)
    if not serializer.is_valid():
        return error_response("AUTH-001", serializer.errors)
    set_password(
        serializer.validated_data["uid"],
        serializer.validated_data["password"],
        serializer.validated_data["access_token"],
    )
    return success_response("AUTH-033")


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def list_users(request, org_id):
    serializer = ListUsersRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"success": False, "message": VALIDATION_FAILED, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )
    filter_params = serializer.get_filter_params()
    page_size = serializer.validated_data["page_size"]
    page_number = serializer.validated_data["page_number"]
    result = UserProfileService.list_users(org_id, filter_params, page_size, page_number)
    return Response(
        {
            "success": True,
            "message": "Users fetched successfully" if result["total_records"] else "No users found",
            "total_records": result["total_records"],
            "total_pages": result["total_pages"],
            "page": result["page"],
            "page_size": result["page_size"],
            "results": result["results"],
        },
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def seed_delivery_managers(request):
    is_valid, error_response_obj = verify_secret_key(request)
    if not is_valid:
        return error_response_obj
    serializer = SeedRequestSerializer(data=request.data or {})
    serializer.is_valid()
    organization_id = serializer.validated_data.get("organization_id")
    logger.info(f"Starting Delivery Manager seeding for organization: {organization_id or 'default'}")
    result = UserSeedService.seed_delivery_managers(organization_id=organization_id)
    if result["success"]:
        logger.info(f"Delivery Manager seeding completed successfully: {result}")
        return Response(
            {"success": True, "message": "Delivery Manager seeding completed successfully", "data": result},
            status=status.HTTP_200_OK,
        )
    logger.warning(f"Delivery Manager seeding failed: {result}")
    return Response(
        {"success": False, "message": "Delivery Manager seeding failed", "data": result},
        status=status.HTTP_400_BAD_REQUEST,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def seed_employees(request):
    is_valid, error_response_obj = verify_secret_key(request)
    if not is_valid:
        return error_response_obj
    serializer = SeedRequestSerializer(data=request.data or {})
    serializer.is_valid()
    organization_id = serializer.validated_data.get("organization_id")
    logger.info(f"Starting Employee seeding for organization: {organization_id or 'default'}")
    result = EmployeeSeedService.seed_employees(organization_id=organization_id)
    if result["success"]:
        logger.info(f"Employee seeding completed successfully: {result}")
        return Response(
            {"success": True, "message": "Employee seeding completed successfully", "data": result},
            status=status.HTTP_200_OK,
        )
    logger.warning(f"Employee seeding failed: {result}")
    return Response(
        {"success": False, "message": "Employee seeding failed", "data": result},
        status=status.HTTP_400_BAD_REQUEST,
    )

"""
pulse_app/controller/user_controller.py

Thin HTTP layer for user endpoints.
All business/DB logic lives in the service layer.
AppException raised in services is caught by custom_exception_handler.
"""
import logging

from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated

from pulse_app.serializers.user_serializer import (
    PersonalProfileCreateSerializer,
    DepartmentDesignationSerializer,
    ReportingToDropdownSerializer,
    EducationProfileSerializer,
    VerifyActivationSerializer,
    SetPasswordSerializer,
    UnifiedUserSerializer,
)
from pulse_app.serializers.user_request_serializers import (
    ListUsersRequestSerializer,
    SeedRequestSerializer,
)
from pulse_app.service.user_service import invite_user, verify_activation, set_password
from pulse_app.service.user_profile_service import UserProfileService
from pulse_app.service.user_seed_service import UserSeedService
from pulse_app.service.employee_seed_service import EmployeeSeedService
from pulse_app.service.unified_user_service import UnifiedUserService
from pulse_app.utils.verification import verify_secret_key
from pulse_app.utils.exception_handler import (
    AppException,
    success_response,
    error_response,
    validation_error_response,
    api_response,
)

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════
#  UNIFIED USER CRUD
# ═══════════════════════════════════════════════════════════════

@extend_schema(
    summary="Create User",
    description=(
        "Create a user with any combination of sections (personal, education, skill). "
        "personal.email is required. Each section is optional — send only what you have."
    ),
    request=UnifiedUserSerializer,
    tags=["User"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_user(request, org_id):
    """Validate body → delegate to UnifiedUserService.create_user → return response."""
    serializer = UnifiedUserSerializer(data=request.data, context={"request": request})
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("create_user called org=%s by user=%s", org_id, request.user.id)
    data = UnifiedUserService.create_user(org_id, serializer.validated_data, request.user)
    return success_response("USER-001", data)


@extend_schema(
    summary="Get User",
    description="Fetch full user profile — personal + education + skill in one response.",
    tags=["User"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("user_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_user(request, org_id, user_id):
    """Delegate to UnifiedUserService.get_user — raises AppException if not found."""
    logger.info("get_user called user_id=%s org=%s", user_id, org_id)
    data = UnifiedUserService.get_user(org_id, user_id)
    return success_response("USER-002", data)


@extend_schema(
    summary="Update User",
    description="Update all sections. Send only the sections you want to update. Education is fully replaced when sent.",
    request=UnifiedUserSerializer,
    tags=["User"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("user_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_user(request, org_id, user_id):
    """Validate body → delegate to UnifiedUserService.update_user → return response."""
    serializer = UnifiedUserSerializer(
        data=request.data, context={"request": request, "user_id": user_id}
    )
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("update_user called user_id=%s org=%s by user=%s", user_id, org_id, request.user.id)
    data = UnifiedUserService.update_user(org_id, user_id, serializer.validated_data, request.user)
    return success_response("USER-003", data)


@extend_schema(
    summary="Delete User",
    description="Soft-delete a user by setting is_deleted=True.",
    tags=["User"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("user_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_user(request, org_id, user_id):
    """Delegate to UnifiedUserService.delete_user — raises AppException if not found."""
    logger.info("delete_user called user_id=%s org=%s by user=%s", user_id, org_id, request.user.id)
    data = UnifiedUserService.delete_user(org_id, user_id, request.user)
    return success_response("USER-004", data)


# ═══════════════════════════════════════════════════════════════
#  USER PROFILE — PERSONAL / EDUCATION / DROPDOWN
# ═══════════════════════════════════════════════════════════════

@extend_schema(
    summary="Create Personal Profile",
    description="Create a personal profile for an existing user in the organisation.",
    request=PersonalProfileCreateSerializer,
    tags=["User"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_personal_profile(request, org_id):
    serializer = PersonalProfileCreateSerializer(
        data=request.data, context={"request": request, "org_id": org_id}
    )
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("create_personal_profile org=%s by user=%s", org_id, request.user.id)
    user, profile, org_name = UserProfileService.create_personal_profile(
        org_id, serializer.validated_data, request.user
    )
    invite_user(user, org_name)
    return success_response("USER-001", data={
        "user_id": str(user.id),
        "profile_id": str(profile.id),
        "name": f"{user.first_name} {user.last_name}",
        "email": user.email,
    })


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


@extend_schema(
    summary="Create Education Profile",
    description="Create education profile (school and/or college records) for a user.",
    request=EducationProfileSerializer,
    tags=["User"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_education_profile(request, org_id):
    serializer = EducationProfileSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    user_id = request.data.get("user_id")
    if not user_id:
        raise AppException("USER-400")

    logger.info("create_education_profile for user_id=%s org=%s", user_id, org_id)
    data = UserProfileService.create_education_profile(user_id, serializer.validated_data, request.user)
    return success_response("EDU-001", data)


# ═══════════════════════════════════════════════════════════════
#  LIST USERS
# ═══════════════════════════════════════════════════════════════

@extend_schema(
    summary="List Users",
    description="Paginated list of users in an organisation with optional filters.",
    request=ListUsersRequestSerializer,
    tags=["User"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def list_users(request, org_id):
    serializer = ListUsersRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    filter_params = serializer.get_filter_params()
    page_size = serializer.validated_data["page_size"]
    page_number = serializer.validated_data["page_number"]

    logger.info("list_users called org=%s", org_id)
    result = UserProfileService.list_users(org_id, filter_params, page_size, page_number)
    return api_response("USER-002", data={
        "total_records": result["total_records"],
        "total_pages": result["total_pages"],
        "page": result["page"],
        "page_size": result["page_size"],
        "results": result["results"],
    })


# ═══════════════════════════════════════════════════════════════
#  AUTH — ACTIVATION / SET PASSWORD
# ═══════════════════════════════════════════════════════════════

@extend_schema(
    summary="Verify Activation",
    description="Verify an account activation link. Returns activation status.",
    request=VerifyActivationSerializer,
    tags=["Auth"],
)
@api_view(["POST"])
@permission_classes([AllowAny])
def verify_activation_api(request):
    serializer = VerifyActivationSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("verify_activation_api called")
    data = verify_activation(
        serializer.validated_data["uid"],
        serializer.validated_data["token"],
    )
    return success_response("AUTH-030", data)


@extend_schema(
    summary="Set Password",
    description="Set a new password for an activated account.",
    request=SetPasswordSerializer,
    tags=["Auth"],
)
@api_view(["POST"])
@permission_classes([AllowAny])
def set_password_api(request):
    serializer = SetPasswordSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("set_password_api called")
    set_password(
        serializer.validated_data["uid"],
        serializer.validated_data["password"],
        serializer.validated_data["access_token"],
    )
    return success_response("AUTH-033")


# ═══════════════════════════════════════════════════════════════
#  SEED ENDPOINTS
# ═══════════════════════════════════════════════════════════════

@extend_schema(
    summary="Seed Delivery Managers",
    description="Seed delivery manager users from CSV. Requires secret key.",
    tags=["Seed"],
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

    logger.info("seed_delivery_managers started org=%s", organization_id or "default")
    result = UserSeedService.seed_delivery_managers(organization_id=organization_id)

    if result["success"]:
        logger.info("seed_delivery_managers completed: %s", result)
        return success_response("USER-002", data=result)

    logger.warning("seed_delivery_managers failed: %s", result)
    raise AppException("USER-500")


@extend_schema(
    summary="Seed Employees",
    description="Seed employee users from CSV. Requires secret key.",
    tags=["Seed"],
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

    logger.info("seed_employees started org=%s", organization_id or "default")
    result = EmployeeSeedService.seed_employees(organization_id=organization_id)

    if result["success"]:
        logger.info("seed_employees completed: %s", result)
        return success_response("USER-002", data=result)

    logger.warning("seed_employees failed: %s", result)
    raise AppException("USER-500")
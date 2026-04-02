"""
pulse_app/controller/dropdown_controller.py
 
Thin HTTP layer for ALL dropdown/lookup endpoints.
Region, role, tech lead, devops — all consolidated here.
"""
import logging
 
from django.http import JsonResponse
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from pulse_app.constants.project.project_codes import ProjectCodes
 
import pulse_app.serializers.dropdown_serializers
from pulse_app.serializers.industry_serializers import IndustryRequestSerializer 
    

from pulse_app.service.dropdown_service import (
    get_project_type_dropdown_service,
    get_client_dropdown_service,
    get_delivery_manager_dropdown_service,
    get_designation_dropdown_service,
    get_project_status_dropdown_service,
    get_currency_dropdown_service,
    get_departments_designations_service,
    get_reporting_to_service,
    get_university_dropdown_service,
    get_degree_dropdown_service,
    get_regions_dropdown_service,
    get_roles_dropdown_service,
    get_tech_leads_service,
    get_devops_users_service,
    get_client_delivery_manager_service,
    get_industry_dropdown_service,
)
from pulse_app.service.industry_service import (                                 # ← NEW
    create_industry_service,
    update_industry_service,
    delete_industry_service,
)
from pulse_app.constants.user_codes import UserCodes
from pulse_app.constants.client_codes import ClientCodes
from pulse_app.utils.exception_handler import (
    AppException,
    success_response,
    validation_error_response,
)
 
from pulse_app.serializers.billing_type_serializer import BillingTypeSerializer
from pulse_app.service.billing_type_service import BillingTypeService
from pulse_app.model import BillingType
 
logger = logging.getLogger(__name__)
 
 
# ── Home ──────────────────────────────────────────────────────
 
def home(request):
    return JsonResponse({"success": True, "message": "Pulse API is running."})
 
 
# ── Project Type ──────────────────────────────────────────────
 
@extend_schema(summary="Project Types Dropdown", tags=["Dropdown"],
    parameters=[OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH)])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_type_dropdown(request, org_id):
    logger.info("get_project_type_dropdown org=%s", org_id)
    data = get_project_type_dropdown_service(org_id)
    return success_response(UserCodes.Success.DROPDOWN_FETCHED_SUCCESSFULLY, data=pulse_app.serializers.dropdown_serializers.SimpleDropdownSerializer(data, many=True).data)
 
 
# ── Client ────────────────────────────────────────────────────
 
@extend_schema(summary="Clients Dropdown", tags=["Dropdown"],
    parameters=[OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH)])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_client_dropdown(request, org_id):
    logger.info("get_client_dropdown org=%s", org_id)
    data = get_client_dropdown_service(org_id)
    return success_response(UserCodes.Success.DROPDOWN_FETCHED_SUCCESSFULLY, data=pulse_app.serializers.dropdown_serializers.SimpleDropdownSerializer(data, many=True).data)
 
 
# ── Delivery Manager ──────────────────────────────────────────
 
@extend_schema(summary="Delivery Managers Dropdown", tags=["Dropdown"],
    parameters=[OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH)])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_delivery_manager_dropdown(request, org_id):
    logger.info("get_delivery_manager_dropdown org=%s", org_id)
    data = get_delivery_manager_dropdown_service(org_id)
    return success_response(UserCodes.Success.DROPDOWN_FETCHED_SUCCESSFULLY, data=pulse_app.serializers.dropdown_serializers.SimpleDropdownSerializer(data, many=True).data)
 
 
# ── Designation ───────────────────────────────────────────────
 
@extend_schema(summary="Designations Dropdown", tags=["Dropdown"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_designation_dropdown(request):
    logger.info("get_designation_dropdown called")
    data = get_designation_dropdown_service()
    return success_response(UserCodes.Success.DROPDOWN_FETCHED_SUCCESSFULLY, data=pulse_app.serializers.dropdown_serializers.SimpleDropdownSerializer(data, many=True).data)
 
 
# ── Project Status ────────────────────────────────────────────
 
@extend_schema(summary="Project Status Dropdown", tags=["Dropdown"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_status_dropdown(request):
    logger.info("get_project_status_dropdown called")
    data = get_project_status_dropdown_service()
    return success_response(UserCodes.Success.DROPDOWN_FETCHED_SUCCESSFULLY, data=pulse_app.serializers.dropdown_serializers.SimpleDropdownSerializer(data, many=True).data)
 
 
# ── Currency ──────────────────────────────────────────────────
 
@extend_schema(summary="Currencies Dropdown", tags=["Dropdown"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_currency_dropdown(request):
    logger.info("get_currency_dropdown called")
    data = get_currency_dropdown_service()
    return success_response(UserCodes.Success.DROPDOWN_FETCHED_SUCCESSFULLY, data=pulse_app.serializers.dropdown_serializers.CurrencyDropdownSerializer(data, many=True).data)
 
 
# ── Departments + Designations ────────────────────────────────
 
@extend_schema(summary="Departments & Designations Dropdown", tags=["Dropdown"],
    parameters=[OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH)])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dept_desig(request, org_id):
    logger.info("dept_desig org=%s", org_id)
    departments = get_departments_designations_service(org_id)
    serializer  = pulse_app.serializers.dropdown_serializers.DepartmentDesignationSerializer(departments, many=True, context={"org_id": org_id})
    return success_response(UserCodes.Success.DROPDOWN_FETCHED_SUCCESSFULLY, data=serializer.data)
 
 
# ── Reporting-To ──────────────────────────────────────────────
 
@extend_schema(summary="Reporting-To Dropdown", tags=["Dropdown"],
    parameters=[OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH)])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def reporting_to(request, org_id):
    logger.info("reporting_to org=%s", org_id)
    users      = get_reporting_to_service(org_id)
    serializer = pulse_app.serializers.dropdown_serializers.ReportingToDropdownSerializer(users, many=True)
    return success_response(UserCodes.Success.DROPDOWN_FETCHED_SUCCESSFULLY, data=serializer.data)
 
 
# ── Universities ──────────────────────────────────────────────
 
@extend_schema(summary="Universities Dropdown", tags=["Dropdown"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def university_dropdown(request):
    logger.info("university_dropdown called")
    return success_response(UserCodes.Success.DROPDOWN_FETCHED_SUCCESSFULLY, data=get_university_dropdown_service())
 
 
# ── Degrees ───────────────────────────────────────────────────
 
@extend_schema(summary="Degrees Dropdown", tags=["Dropdown"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def degree_dropdown(request):
    logger.info("degree_dropdown called")
    return success_response(UserCodes.Success.DROPDOWN_FETCHED_SUCCESSFULLY, data=get_degree_dropdown_service())
 
 
# ── Regions ───────────────────────────────────────────────────
 
@extend_schema(summary="Regions Dropdown", tags=["Dropdown"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_regions(request):
    logger.info("list_regions called")
    return success_response(UserCodes.Success.DROPDOWN_FETCHED_SUCCESSFULLY, data=get_regions_dropdown_service())
 
 
# ── Roles ─────────────────────────────────────────────────────
 
@extend_schema(summary="Roles Dropdown", tags=["Dropdown"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_roles(request):
    logger.info("list_roles called")
    return success_response(UserCodes.Success.DROPDOWN_FETCHED_SUCCESSFULLY, data=get_roles_dropdown_service())
 
 
# ── Tech Lead ─────────────────────────────────────────────────
 
@extend_schema(summary="Tech Lead Dropdown", tags=["Dropdown"],
    parameters=[OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH)])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def tech_lead(request, org_id):
    logger.info("tech_lead dropdown org=%s", org_id)
    users      = get_tech_leads_service(org_id)
    serializer = pulse_app.serializers.dropdown_serializers.UserNameDropdownSerializer(users, many=True)
    return success_response(UserCodes.Success.DROPDOWN_FETCHED_SUCCESSFULLY, data=serializer.data)
 
 
# ── DevOps Members ────────────────────────────────────────────
 
@extend_schema(summary="DevOps Reviewer Dropdown", tags=["Dropdown"],
    parameters=[OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH)])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def devops_dropdown(request, org_id):
    logger.info("devops_dropdown org=%s", org_id)
    users      = get_devops_users_service(org_id)
    serializer = pulse_app.serializers.dropdown_serializers.UserNameDropdownSerializer(users, many=True)
    return success_response(UserCodes.Success.DROPDOWN_FETCHED_SUCCESSFULLY, data=serializer.data)
 
 
# ── Client Delivery Manager ───────────────────────────────────
 
@extend_schema(summary="Get Client Delivery Manager", tags=["Dropdown"],
    parameters=[
        OpenApiParameter("org_id",    OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("client_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_client_delivery_manager(request, org_id, client_id):
    logger.info("get_client_delivery_manager org=%s client=%s", org_id, client_id)
    manager = get_client_delivery_manager_service(org_id, client_id)
    return success_response(ClientCodes.Success.DELIVERY_MANAGER_FETCHED_SUCCESSFULLY, data={"delivery_manager": manager})
 
 
# ── Industries ────────────────────────────────────────────────
 
@extend_schema(summary="Industries Dropdown", tags=["Dropdown"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def industry_dropdown(request):
    """GET  industries/dropdown  — list all active industries."""
    logger.info("industry_dropdown called")
    data = get_industry_dropdown_service()
    return success_response(
        UserCodes.Success.DROPDOWN_FETCHED_SUCCESSFULLY,
        data=pulse_app.serializers.dropdown_serializers.IndustryDropdownSerializer(data, many=True).data,
    )
 
 
@extend_schema(summary="Create Industry", tags=["Dropdown"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_industry(request):
    """POST  industries/  — add a new industry."""
    logger.info("create_industry called")
    ser = IndustryRequestSerializer(data=request.data)
    if not ser.is_valid():
        return validation_error_response(ser.errors)
    data = create_industry_service(ser.validated_data["name"])
    return success_response(UserCodes.Success.DROPDOWN_FETCHED_SUCCESSFULLY, data=data)
 
 
@extend_schema(summary="Update Industry", tags=["Dropdown"],
    parameters=[OpenApiParameter("industry_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH)])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_industry(request, industry_id):
    """PUT  industries/<industry_id>/  — update industry name."""
    logger.info("update_industry id=%s", industry_id)
    ser = IndustryRequestSerializer(data=request.data)
    if not ser.is_valid():
        return validation_error_response(ser.errors)
    data = update_industry_service(str(industry_id), ser.validated_data["name"])
    return success_response(UserCodes.Success.DROPDOWN_FETCHED_SUCCESSFULLY, data=data)
 
 
@extend_schema(summary="Delete Industry", tags=["Dropdown"],
    parameters=[OpenApiParameter("industry_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH)])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_industry(request, industry_id):
    """DELETE  industries/<industry_id>/  — soft-delete an industry."""
    logger.info("delete_industry id=%s", industry_id)
    data = delete_industry_service(str(industry_id))
    return success_response(UserCodes.Success.DROPDOWN_FETCHED_SUCCESSFULLY, data=data)
 
 
# ── Billing Type ──────────────────────────────────────────────
 
# CREATE
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_billing_type(request, org_id, user_id):
    serializer = BillingTypeSerializer(data=request.data, context={"org_id": org_id})
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)
    obj = BillingTypeService.create_billing_type(serializer.validated_data, user_id)
    return success_response(
        ProjectCodes.Success.BILLING_TYPE_CREATED_SUCCESSFULLY,
        data={"id": str(obj.id)}
    )
 
 
# UPDATE
@api_view(["PUT", "DELETE"])
@permission_classes([IsAuthenticated])
def billing_type_detail(request, org_id, user_id, billing_type_id):
    try:
        instance = BillingTypeService.get_billing_type(billing_type_id)
    except Exception as e:
        return validation_error_response({"error": str(e)})
 
    if request.method == "PUT":
        serializer = BillingTypeSerializer(data=request.data, context={"org_id": org_id})
        if not serializer.is_valid():
            return validation_error_response(serializer.errors)
        BillingTypeService.update_billing_type(instance, serializer.validated_data, user_id)
        return success_response(ProjectCodes.Success.BILLING_TYPE_UPDATED_SUCCESSFULLY)
 
    if request.method == "DELETE":
        BillingTypeService.delete_billing_type(billing_type_id)
        return success_response(ProjectCodes.Success.BILLING_TYPE_DELETED_SUCCESSFULLY)
 
 
# GET DROPDOWN
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_billing_type_dropdown(request, org_id, user_id):
    data = BillingTypeService.get_dropdown()
    return success_response(
        ProjectCodes.Success.BILLING_TYPE_FETCHED_SUCCESSFULLY,
        data=list(data)
    )
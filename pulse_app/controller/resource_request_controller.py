"""
pulse_app/controller/resource_request_controller.py

Thin HTTP layer — validates input via serializers, delegates to service,
returns success_response. No business logic here.

Endpoints:
  GET    /org/:id/resource-requests/employees          → list_employees
  GET    /org/:id/delivery-managers/:dm_id/team        → get_dm_team
  POST   /org/:id/resource-requests                    → create_resource_request
  GET    /org/:id/resource-requests/incoming           → list_incoming_requests
  GET    /org/:id/resource-requests/outgoing           → list_outgoing_requests
  GET    /org/:id/resource-requests                    → list_all_requests  (admin)
  PATCH  /org/:id/resource-requests/:request_id        → update_resource_request
  DELETE /org/:id/resource-requests/:request_id        → cancel_resource_request
  POST   /org/:id/resource-requests/direct-allocation  → dm_direct_allocation
"""
import logging

from drf_spectacular.utils import extend_schema, OpenApiParameter
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.constants.rr_codes import RRCodes
from pulse_app.serializers.resource_request_serializer import (
    ResourceRequestCreateSerializer,
    ResourceRequestUpdateSerializer,
)
from pulse_app.service.resource_request_service import ResourceRequestService
from pulse_app.utils.exception_handler import success_response, validation_error_response

logger = logging.getLogger(__name__)


# ── Employee listing ──────────────────────────────────────────────────────────

@extend_schema(
    summary="List employees with DM, role, designation, allocation %",
    tags=["Resource Requests"],
    parameters=[
        OpenApiParameter("dm_id",          str,  location="query", required=False),
        OpenApiParameter("role",           str,  location="query", required=False),
        OpenApiParameter("designation",    str,  location="query", required=False),
        OpenApiParameter("available_only", bool, location="query", required=False),
        OpenApiParameter("search",         str,  location="query", required=False),
        OpenApiParameter("page",           int,  location="query", required=False),
        OpenApiParameter("page_size",      int,  location="query", required=False),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_employees(request, org_id):
    filters = {
        "dm_id":          request.query_params.get("dm_id"),
        "role":           request.query_params.get("role"),
        "designation":    request.query_params.get("designation"),
        "available_only": request.query_params.get("available_only"),
        "search":         request.query_params.get("search"),
        "page":           request.query_params.get("page", 1),
        "page_size":      request.query_params.get("page_size", 20),
    }
    logger.info("list_employees org=%s filters=%s", org_id, filters)
    data = ResourceRequestService.list_employees(org_id, filters)
    return success_response(RRCodes.Success.EMPLOYEES_FETCHED, data=data)


# ── DM team view ──────────────────────────────────────────────────────────────

@extend_schema(
    summary="Get employees under a specific Delivery Manager",
    tags=["Resource Requests"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_dm_team(request, org_id, dm_id):
    logger.info("get_dm_team org=%s dm=%s", org_id, dm_id)
    data = ResourceRequestService.get_dm_team(org_id, dm_id)
    return success_response(RRCodes.Success.DM_TEAM_FETCHED, data=data)


# ── Create resource request ───────────────────────────────────────────────────

@extend_schema(
    summary="Raise a resource request to another Delivery Manager",
    tags=["Resource Requests"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_resource_request(request, org_id):
    serializer = ResourceRequestCreateSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("create_resource_request org=%s by=%s", org_id, request.user.id)
    data = ResourceRequestService.create(org_id, serializer.validated_data, request.user)
    return success_response(RRCodes.Success.REQUEST_CREATED, data=data)


# ── List incoming ─────────────────────────────────────────────────────────────

@extend_schema(
    summary="List resource requests received by the current DM",
    tags=["Resource Requests"],
    parameters=[
        OpenApiParameter("status",    str, location="query", required=False,
                         description="pending | approved | rejected"),
        OpenApiParameter("page",      int, location="query", required=False),
        OpenApiParameter("page_size", int, location="query", required=False),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_incoming_requests(request, org_id):
    filters = {
        "status":    request.query_params.get("status"),
        "page":      request.query_params.get("page", 1),
        "page_size": request.query_params.get("page_size", 10),
    }
    logger.info("list_incoming_requests org=%s user=%s", org_id, request.user.id)
    data = ResourceRequestService.list_incoming(org_id, request.user, filters)
    return success_response(RRCodes.Success.REQUESTS_FETCHED, data=data)


# ── List outgoing ─────────────────────────────────────────────────────────────

@extend_schema(
    summary="List resource requests raised by the current DM",
    tags=["Resource Requests"],
    parameters=[
        OpenApiParameter("status",    str, location="query", required=False),
        OpenApiParameter("page",      int, location="query", required=False),
        OpenApiParameter("page_size", int, location="query", required=False),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_outgoing_requests(request, org_id):
    filters = {
        "status":    request.query_params.get("status"),
        "page":      request.query_params.get("page", 1),
        "page_size": request.query_params.get("page_size", 10),
    }
    logger.info("list_outgoing_requests org=%s user=%s", org_id, request.user.id)
    data = ResourceRequestService.list_outgoing(org_id, request.user, filters)
    return success_response(RRCodes.Success.REQUESTS_FETCHED, data=data)


# ── Admin — list all ──────────────────────────────────────────────────────────

@extend_schema(
    summary="Admin — list all resource requests in the organisation",
    tags=["Resource Requests"],
    parameters=[
        OpenApiParameter("status",           str,  location="query", required=False),
        OpenApiParameter("requested_by_id",  str,  location="query", required=False),
        OpenApiParameter("requested_to_id",  str,  location="query", required=False),
        OpenApiParameter("project_id",       str,  location="query", required=False),
        OpenApiParameter("page",             int,  location="query", required=False),
        OpenApiParameter("page_size",        int,  location="query", required=False),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_all_requests(request, org_id):
    filters = {
        "status":           request.query_params.get("status"),
        "requested_by_id":  request.query_params.get("requested_by_id"),
        "requested_to_id":  request.query_params.get("requested_to_id"),
        "project_id":       request.query_params.get("project_id"),
        "page":             request.query_params.get("page", 1),
        "page_size":        request.query_params.get("page_size", 10),
    }
    logger.info("list_all_requests org=%s by admin=%s", org_id, request.user.id)
    data = ResourceRequestService.list_all(org_id, filters)
    return success_response(RRCodes.Success.REQUESTS_FETCHED, data=data)


# ── Approve / Reject ──────────────────────────────────────────────────────────

@extend_schema(
    summary="Approve or reject a pending resource request",
    tags=["Resource Requests"],
)
@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def update_resource_request(request, org_id, request_id):
    serializer = ResourceRequestUpdateSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info(
        "update_resource_request org=%s request=%s status=%s by=%s",
        org_id, request_id, request.data.get("status"), request.user.id,
    )
    data = ResourceRequestService.approve_or_reject(
        request_id, org_id, serializer.validated_data, request.user
    )
    code = (
        RRCodes.Success.REQUEST_APPROVED
        if serializer.validated_data["status"] == "approved"
        else RRCodes.Success.REQUEST_REJECTED
    )
    return success_response(code, data=data)


# ── Cancel (requesting DM) ────────────────────────────────────────────────────

@extend_schema(
    summary="Cancel a pending resource request (requesting DM only)",
    tags=["Resource Requests"],
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def cancel_resource_request(request, org_id, request_id):
    logger.info(
        "cancel_resource_request org=%s request=%s by=%s",
        org_id, request_id, request.user.id,
    )
    data = ResourceRequestService.cancel(request_id, org_id, request.user)
    return success_response(RRCodes.Success.REQUEST_CANCELLED, data=data)


# ── DM-01 direct allocation (own employee) ────────────────────────────────────

@extend_schema(
    summary="DM directly allocates their own employee to a project",
    tags=["Resource Requests"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def dm_direct_allocation(request, org_id):
    """
    When DM-01 allocates one of their OWN employees to a project directly
    (no cross-DM request needed), this endpoint creates the assignment and
    sends a notification email to the employee with full project context.

    Body: { "project_id": "uuid", "employee_id": "uuid" }
    """
    project_id  = request.data.get("project_id")
    employee_id = request.data.get("employee_id")
    if not project_id or not employee_id:
        return validation_error_response(
            {"detail": "project_id and employee_id are required."}
        )

    logger.info(
        "dm_direct_allocation org=%s project=%s employee=%s by=%s",
        org_id, project_id, employee_id, request.user.id,
    )
    data = ResourceRequestService.dm_allocate_own_employee(
        org_id,
        {"project_id": project_id, "employee_id": employee_id},
        request.user,
    )
    return success_response(RRCodes.Success.REQUEST_APPROVED, data=data)
"""
pulse_app/controller/client_controller.py

Thin HTTP layer: validate → call ClientService → return response.
All errors are raised as AppException and handled by custom_exception_handler.
"""
import logging

from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated

from pulse_app.serializers.client import ClientCreateSerializer
from pulse_app.serializers.client_list_serializer import ClientListSerializer
from pulse_app.serializers.client_request_serializers import (
    ListClientsRequestSerializer,
    DeleteClientRequestSerializer,
    UpdateClientRequestSerializer,
)
from pulse_app.service.client_service import ClientService
from pulse_app.utils.exception_handler import (
    AppException,
    success_response,
    validation_error_response,
    api_response,
)

logger = logging.getLogger(__name__)


# ── Create Client ─────────────────────────────────────────────────────────────

@extend_schema(
    summary="Create Client",
    description="Create a new client for the authenticated user's organisation.",
    request=ClientCreateSerializer,
    tags=["Client"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_client(request):
    """Validate body → create via ClientService → return success response."""
    serializer = ClientCreateSerializer(data=request.data, context={"request": request})
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    organisation_id = request.user.organization_id
    logger.info("create_client called by user=%s org=%s", request.user.id, organisation_id)

    # AppException raised inside service propagates to custom_exception_handler
    client = ClientService.create_client(serializer.validated_data, organisation_id)
    response_serializer = ClientListSerializer(client)
    data = dict(response_serializer.data)
    data["score"] = 100
    return success_response("CLIENT-001", data=data)


# ── List Clients ──────────────────────────────────────────────────────────────

@extend_schema(
    summary="List Clients",
    description="Paginated list of clients for a given organisation with optional filters.",
    request=ListClientsRequestSerializer,
    tags=["Client"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def list_clients(request, org_id):
    """Validate body → list via ClientService → return paginated response."""
    serializer = ListClientsRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("list_clients called for org=%s", org_id)
    filter_params = serializer.get_filter_params()
    page_size = serializer.validated_data["page_size"]
    page_number = serializer.validated_data["page_number"]

    result = ClientService.list_clients(org_id, filter_params, page_size, page_number)
    list_serializer = ClientListSerializer(result["queryset"], many=True)
    data = list(list_serializer.data)
    for item in data:
        item["score"] = 100

    total_records = result["total_records"]
    return api_response("CLIENT-002", data={
        "total_records": total_records,
        "page_size": result["page_size"],
        "page_number": result["page_number"],
        "total_page": result["total_page"],
        "data":data,
    })


# ── View Client ───────────────────────────────────────────────────────────────

@extend_schema(
    summary="Get Client Detail",
    description="Fetch details of a single client by ID.",
    tags=["Client"],
    parameters=[
        OpenApiParameter("client_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def view_client(request, client_id):
    """Fetch single client via ClientService — raises AppException if not found."""
    logger.info("view_client called client_id=%s", client_id)
    # ClientService.get_client_detail raises AppException("CLIENT-NOT-FOUND") if missing
    data = ClientService.get_client_detail(client_id)
    return success_response("CLIENT-003", data=[data])


# ── Update Client ─────────────────────────────────────────────────────────────

@extend_schema(
    summary="Update Client",
    description="Update client details. Supports partial updates.",
    request=UpdateClientRequestSerializer,
    tags=["Client"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("client_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("user_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_client(request, org_id, client_id, user_id):
    """Validate body → update via ClientService → return success response."""
    serializer = UpdateClientRequestSerializer(data=request.data, partial=True)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("update_client called client_id=%s by user=%s", client_id, user_id)
    # ClientService.update_client raises AppException("CLIENT-NOT-FOUND") if missing
    updated = ClientService.update_client(client_id, org_id, serializer.validated_data, user_id)
    return success_response("CLIENT-UPDATE-001", data={"client_id": str(updated.id)})


# ── Delete Client ─────────────────────────────────────────────────────────────

@extend_schema(
    summary="Delete Client",
    description="Soft-delete a client. Requires user_id in request body.",
    request=DeleteClientRequestSerializer,
    tags=["Client"],
    parameters=[
        OpenApiParameter("client_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_client(request, client_id, *args, **kwargs):
    """Validate body → soft-delete via ClientService → return success response."""
    serializer = DeleteClientRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    user_id = serializer.validated_data["user_id"]
    logger.info("delete_client called client_id=%s by user=%s", client_id, user_id)
    # ClientService.delete_client raises AppException on not-found
    ClientService.delete_client(client_id, user_id)
    return success_response("CLIENT-005")

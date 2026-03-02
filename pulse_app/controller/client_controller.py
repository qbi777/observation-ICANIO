"""
Client controller: HTTP only — validate request, call service, return response.
Uses common exception_handler (AppException, error_response, success_response, validation_error_response).
"""
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

from pulse_app.serializers.client import ClientCreateSerializer
from pulse_app.serializers.client_list_serializer import ClientListSerializer
from pulse_app.serializers.client_request_serializers import (
    ListClientsRequestSerializer,
    DeleteClientRequestSerializer,
    UpdateClientRequestSerializer,
)
from pulse_app.service.client_service import ClientService
from pulse_app.utils.exception_handler import AppException, error_response, success_response, validation_error_response


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_client(request, *args, **kwargs):
    """Validate body with ClientCreateSerializer; create via ClientService; return response."""
    serializer = ClientCreateSerializer(data=request.data, context={"request": request})
    try:
        serializer.is_valid(raise_exception=True)
    except AppException as exc:
        return error_response(getattr(exc, "code", "VALIDATION_ERROR"))

    try:
        organisation_id = request.user.organization_id
        client = ClientService.create_client(serializer.validated_data, organisation_id)
        response_serializer = ClientListSerializer(client)
        # Add score if needed for consistency with list
        data = dict(response_serializer.data)
        data["score"] = 100
        return success_response("CLIENT-001", data=data)
    except AppException as exc:
        return error_response(getattr(exc, "code", "ERROR"))
    except Exception as exc:
        return error_response("CLIENT-004", error=str(exc))


@api_view(["POST"])
@permission_classes([AllowAny])
def list_clients(request, org_id):
    """Validate body with ListClientsRequestSerializer; list via ClientService; return response."""
    serializer = ListClientsRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    filter_params = serializer.get_filter_params()
    page_size = serializer.validated_data["page_size"]
    page_number = serializer.validated_data["page_number"]

    result = ClientService.list_clients(org_id, filter_params, page_size, page_number)
    list_serializer = ClientListSerializer(result["queryset"], many=True)
    data = list_serializer.data
    for item in data:
        item["score"] = 100

    total_records = result["total_records"]
    return Response(
        {
            "message": "Success" if total_records > 0 else "No result found",
            "total_records": total_records,
            "page_size": result["page_size"],
            "page_number": result["page_number"],
            "total_page": result["total_page"],
            "data": data,
        },
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def view_client(request, client_id):
    """Get single client via ClientService; return response."""
    data = ClientService.get_client_detail(client_id)
    if data is None:
        return Response(
            {"success": False, "message": "Client not found", "data": []},
            status=status.HTTP_200_OK,
        )
    return Response(
        {"success": True, "message": "Client details fetched successfully", "data": [data]},
        status=status.HTTP_200_OK,
    )


@api_view(["PUT"])
@permission_classes([AllowAny])
def update_client(request, org_id, client_id, user_id):
    """Validate body with UpdateClientRequestSerializer; update via ClientService; return response."""
    serializer = UpdateClientRequestSerializer(data=request.data, partial=True)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    updated = ClientService.update_client(
        client_id, org_id, serializer.validated_data, user_id
    )
    if updated is None:
        return Response(
            {"success": False, "message": "Client not found", "data": []},
            status=status.HTTP_404_NOT_FOUND,
        )
    return Response(
        {"success": True, "message": "Client updated successfully", "data": {"client_id": str(updated.id)}},
        status=status.HTTP_200_OK,
    )


@api_view(["DELETE"])
@permission_classes([AllowAny])
def delete_client(request, client_id, *args, **kwargs):
    """Validate body with DeleteClientRequestSerializer; soft-delete via ClientService; return response."""
    serializer = DeleteClientRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)
    user_id = serializer.validated_data["user_id"]

    try:
        ClientService.delete_client(client_id, user_id)
        return success_response("CLIENT_DELETED_SUCCESS", data=None)
    except AppException as exc:
        return error_response(getattr(exc, "code", "ERROR"), error=str(exc))
    except Exception as exc:
        return error_response("CLIENT-004", error=str(exc))

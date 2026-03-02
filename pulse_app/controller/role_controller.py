"""Role controller: validate → service → response."""
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

from pulse_app.serializers.role import RoleDropdownSerializer
from pulse_app.service.role_service import list_roles as get_roles_list


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_roles(request):
    try:
        roles = get_roles_list()
        serializer = RoleDropdownSerializer(roles, many=True)
        return Response({
            "success": True,
            "data": serializer.data,
            "message": "Roles fetched successfully.",
        }, status=status.HTTP_200_OK)
    except Exception as e:
        return Response({
            "success": False,
            "message": "Internal Server Error",
            "errors": str(e),
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

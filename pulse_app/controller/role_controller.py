from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from pulse_app.model.role import Role
from pulse_app.serializers.role import RoleDropdownSerializer


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def list_roles(request):
    try:
        roles = Role.objects.filter(is_deleted=False)

        serializer = RoleDropdownSerializer(roles, many=True)

        return Response({
            "success": True,
            "data": serializer.data,
            "message": "Roles fetched successfully."
        }, status=status.HTTP_200_OK)

    except Exception as e:
        return Response({
            "success": False,
            "message": "Internal Server Error",
            "errors": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
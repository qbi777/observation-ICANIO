from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny
from pulse_app.model.user import User
from pulse_app.model.role import Role
from pulse_app.serializers.user import UserDropdownSerializer

#class ManagedByListController(APIView):
#    """
#    API to get active Delivery Managers for dropdown.
#    """
#    permission_classes = [AllowAny]
@api_view(['GET'])
@permission_classes([AllowAny])
def list_managed_by(request, *args, **kwargs):
        try:
            # Find role_id for Delivery Manager
            dm_role = Role.objects.get(name="Delivery Manager", is_deleted=False)
            
            # Get all users with that role
            managers = User.objects.filter(
                role_id=dm_role.id,
                is_active=True,
                is_deleted=False
            )

            serializer = UserDropdownSerializer(managers, many=True)
            return Response({
                "success": True,
                "data": serializer.data,
                "message": "Delivery Managers fetched successfully."
            }, status=status.HTTP_200_OK)

        except Role.DoesNotExist:
            return Response({
                "success": False,
                "message": "No Delivery Manager role found",
                "data": []
            }, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            return Response({
                "success": False,
                "message": "Internal Server Error",
                "errors": str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

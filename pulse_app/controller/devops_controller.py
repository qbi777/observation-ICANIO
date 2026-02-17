from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny

from pulse_app.models import User
from pulse_app.serializers.devops_serializer import DevOpsDropdownSerializer


@api_view(['GET'])
@permission_classes([AllowAny])
def devops_dropdown(request, org_id):
    # Filter users whose designation is DevOps Engineer or Senior DevOps Engineer
    devops_users = User.objects.filter(
        personal_profile__designation__name__in=["DevOps Engineer", "Senior DevOps Engineer"],
        personal_profile__designation__is_deleted=False,
        organization_id=org_id,
        is_deleted=False
    ).distinct()

    serializer = DevOpsDropdownSerializer(devops_users, many=True)

    return Response({
        "success": True,
        "message": "DevOps reviewers fetched successfully",
        "data": serializer.data
    }, status=status.HTTP_200_OK)

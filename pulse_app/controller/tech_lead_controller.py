from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny

from pulse_app.models import User
from pulse_app.serializers.tech_lead_serializer import TechLeadDropdownSerializer


@api_view(['GET'])
@permission_classes([AllowAny])
def tech_lead(request, org_id):

    tech_leads = User.objects.filter(
        personal_profile__designation__name__iexact="Tech Lead",
        personal_profile__designation__is_deleted=False,
        organization_id=org_id,     # correct field
        is_deleted=False
    ).distinct()

    serializer = TechLeadDropdownSerializer(tech_leads, many=True)

    return Response({
        "success": True,
        "message": "Tech lead fetched successfully",
        "data": serializer.data
    }, status=status.HTTP_200_OK)
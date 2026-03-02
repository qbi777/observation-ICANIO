"""Tech lead controller: validate → service → response."""
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status

from pulse_app.serializers.tech_lead_serializer import TechLeadDropdownSerializer
from pulse_app.service.tech_lead_service import get_tech_leads


@api_view(["GET"])
@permission_classes([AllowAny])
def tech_lead(request, org_id):
    tech_leads = get_tech_leads(org_id)
    serializer = TechLeadDropdownSerializer(tech_leads, many=True)
    return Response({
        "success": True,
        "message": "Tech lead fetched successfully",
        "data": serializer.data,
    }, status=status.HTTP_200_OK)

"""
pulse_app/controller/tech_lead_controller.py

Thin HTTP layer for tech lead dropdown endpoint.
"""
import logging

from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.serializers.tech_lead_serializer import TechLeadDropdownSerializer
from pulse_app.service.tech_lead_service import get_tech_leads
from pulse_app.utils.exception_handler import success_response

logger = logging.getLogger(__name__)


@extend_schema(
    summary="Tech Lead Dropdown",
    description="Get all users who can be assigned as Tech Lead in an organisation.",
    tags=["Dropdown"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def tech_lead(request, org_id):
    logger.info("tech_lead dropdown called org=%s", org_id)
    tech_leads = get_tech_leads(org_id)
    serializer = TechLeadDropdownSerializer(tech_leads, many=True)
    return success_response("USER-DROPDOWN-001", data=serializer.data)

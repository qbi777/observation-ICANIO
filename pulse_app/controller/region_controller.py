"""
pulse_app/controller/region_controller.py

Thin HTTP layer for region dropdown endpoint.
"""
import logging

from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.serializers.region import RegionSerializer
from pulse_app.service.region_service import list_regions as get_regions_list
from pulse_app.utils.exception_handler import success_response

logger = logging.getLogger(__name__)


@extend_schema(
    summary="Regions Dropdown",
    description="Get all available regions.",
    tags=["Dropdown"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_regions(request):
    logger.info("list_regions called")
    regions = get_regions_list()
    serializer = RegionSerializer(regions, many=True)
    return success_response("USER-DROPDOWN-001", data=serializer.data)

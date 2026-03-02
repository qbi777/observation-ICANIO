"""Region controller: validate → service → response."""
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pulse_app.serializers.region import RegionSerializer
from pulse_app.service.region_service import list_regions as get_regions_list


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_regions(request):
    regions = get_regions_list()
    serializer = RegionSerializer(regions, many=True)
    return Response({
        "success": True,
        "data": serializer.data,
        "message": "Regions fetched successfully.",
    })

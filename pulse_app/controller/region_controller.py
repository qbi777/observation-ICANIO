# pulse_app/controllers/region_controller.py
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from pulse_app.models import Region
from pulse_app.serializers.region import RegionSerializer

#class RegionListController(APIView):
#    permission_classes = [AllowAny]
#    def get(self, request):
#        regions = Region.objects.all()
#        serializer = RegionSerializer(regions, many=True)
#        return Response({
#            "success": True,
#            "data": serializer.data
#        })
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def list_regions(request):
    regions = Region.objects.all()
    serializer = RegionSerializer(regions, many=True)
    return Response({
        "success": True,
        "data": serializer.data,
        "message": "Regions fetched successfully."
        })
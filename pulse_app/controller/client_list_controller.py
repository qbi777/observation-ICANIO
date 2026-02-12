from django.db.models import Q, Count
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.db.models import Count
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny 

from pulse_app.model.client import Client
from pulse_app.serializers.client_list_seializer import ClientListSerializer

@api_view(['GET'])
@permission_classes([AllowAny])
def list_clients(request, org_id):

        body = request.data

        filter_data = body.get("filter", {})
        search = filter_data.get("search", "")
        client_id = filter_data.get("client_id", "")
        region_id = filter_data.get("region_id", "")
        managed_id = filter_data.get("managed_id", "")

        page_size = int(body.get("page_size", 10))
        offset = int(body.get("offset", 0))

        queryset = Client.objects.filter(
            organization_id=org_id,
            is_deleted=False,
            is_active=True
        )

        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) |
                Q(managed_by__first_name__icontains=search) |
                Q(managed_by__last_name__icontains=search) |
                Q(region__name__icontains=search)
            )

        if client_id:
            queryset = queryset.filter(id=client_id)

        if region_id:
            queryset = queryset.filter(region_id=region_id)

        if managed_id:
            queryset = queryset.filter(managed_by_id=managed_id)

        queryset = queryset.distinct()

        queryset = queryset.annotate(
            project_count=Count("projects")
        )

        total_records = queryset.count()

        queryset = queryset[offset: offset + page_size]

        serializer = ClientListSerializer(queryset, many=True)

        data = serializer.data
        for item in data:
            item["score"] = 100

        return Response(
            {
                "message": "Success",
                "total_records": total_records,
                "page_size": page_size,
                "offset": offset,
                "data": data
            },
            status=status.HTTP_200_OK
        )

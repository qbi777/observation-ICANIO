from django.db.models import Count
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from pulse_app.model.client import Client


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def view_client(request, client_id):

    try:
        # Get client with project count
        client = Client.objects.filter(
            id=client_id,
            is_deleted=False,
            is_active=True
        ).annotate(
            project_count=Count("projects")
        ).select_related("managed_by", "region").first()

        if not client:
            return Response(
                {
                    "success": False,
                    "message": "Client not found",
                    "data": []
                },
                status=status.HTTP_200_OK
            )

        data = {
            "id": client.id,
            "name": client.name,
            "managed_by": {
                "id": client.managed_by.id,
                "name": f"{client.managed_by.first_name} {client.managed_by.last_name}"
            } if client.managed_by else None,
            "region": {
                "id": client.region.id,
                "name": client.region.name
            } if client.region else None,
            "locality": client.locality,
            "contact_person": client.contact_person,
            "contact_email": client.contact_email,
            "phone": client.phone,
            "project_count": client.project_count,
            "financial_score": 100   # default value
        }

        return Response(
            {
                "success": True,
                "message": "Client details fetched successfully",
                "data": [data]
            },
            status=status.HTTP_200_OK
        )

    except Exception as e:
        return Response(
            {
                "message": "Something went wrong",
                "error": str(e)
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


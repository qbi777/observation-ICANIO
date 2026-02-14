from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework import status
from pulse_app.model.client import Client
from rest_framework.response import Response
from pulse_app.serializers.client_update_serializer import ClientUpdateSerializer


@api_view(['PUT'])
@permission_classes([AllowAny])
def update_client(request, org_id, client_id, user_id):

    try:
        client = Client.objects.filter(
            id=client_id,
            organization_id=org_id,
            is_deleted=False,
            is_active=True
        ).first()

        if not client:
            return Response(
                {
                    "success": False,
                    "message": "Client not found",
                    "data": []
                },
                status=status.HTTP_404_NOT_FOUND
            )

        serializer = ClientUpdateSerializer(
            client,
            data=request.data,
            partial=True
        )

        if serializer.is_valid():
            serializer.save(updated_by_id=user_id)

            return Response(
                {
                    "success": True,
                    "message": "Client updated successfully",
                    "data": {
                        "client_id": str(client.id)  # Make sure UUID is string
                    }
                },
                status=status.HTTP_200_OK
            )

        return Response(
            {
                "success": False,
                "message": "Validation failed",
                "errors": serializer.errors
            },
            status=status.HTTP_400_BAD_REQUEST
        )

    except Exception as e:
        return Response(
            {
                "success": False,
                "message": "Something went wrong",
                "error": str(e)
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

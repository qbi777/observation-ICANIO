import json
import os
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny
from django.conf import settings
from pulse_app.model.client import Client
from pulse_app.model.user import User


# Load messages (optional, if you maintain message json)
try:
    MESSAGES_PATH = os.path.join(
        settings.BASE_DIR,
        'pulse_app',
        'messages',
        'client_messages.json'
    )
    with open(MESSAGES_PATH, 'r') as f:
        CLIENT_MESSAGES = json.load(f)
except Exception:
    CLIENT_MESSAGES = {
        "CLIENT_DELETED_SUCCESS": "Client deleted successfully.",
        "CLIENT_DELETE_FAILED": "Failed to delete client.",
        "CLIENT_NOT_FOUND": "Client not found."
    }


@api_view(['DELETE'])
@permission_classes([AllowAny])
def delete_client(request, client_id, *args, **kwargs):
    """
    Soft delete client (is_deleted = True)
    """

    try:
        client = Client.objects.get(id=client_id, is_deleted=False)
    except Client.DoesNotExist:
        return Response(
            {
                "success": False,
                "message": CLIENT_MESSAGES["CLIENT_NOT_FOUND"],
                "errors": "Invalid client ID."
            },
            status=status.HTTP_404_NOT_FOUND
        )

    # 🔹 Get user_id from request body
    user_id = request.data.get("user_id")

    if not user_id:
        return Response(
            {
                "success": False,
                "message": "User ID is required.",
                "errors": "Please provide user_id in request body."
            },
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response(
            {
                "success": False,
                "message": "Invalid user.",
                "errors": "User not found."
            },
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        # 🔹 Set updated_by
        client.updated_by = user

        # 🔹 Soft delete
        client.is_deleted = True
        client.save()

        return Response(
            {
                "success": True,
                "message": CLIENT_MESSAGES["CLIENT_DELETED_SUCCESS"],
                "data": None
            },
            status=status.HTTP_200_OK
        )

    except Exception as exc:
        return Response(
            {
                "success": False,
                "message": CLIENT_MESSAGES["CLIENT_DELETE_FAILED"],
                "errors": str(exc)
            },
            status=status.HTTP_400_BAD_REQUEST
        )

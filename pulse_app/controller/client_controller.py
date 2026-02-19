import json
import os
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from django.conf import settings
from pulse_app.serializers.client import ClientCreateSerializer
from pulse_app.utils.error_handling import custom_api_exception_handler
from pulse_app.utils.exception_handler import AppException

# # Load messages
try:
    MESSAGES_PATH = os.path.join(settings.BASE_DIR, 'pulse_app', 'messages', 'client_messages.json')
    with open(MESSAGES_PATH, 'r') as f:
        CLIENT_MESSAGES = json.load(f)
except Exception as e:
    # Fallback if file not found
    CLIENT_MESSAGES = {
        "CLIENT_CREATED_SUCCESS": "Client created successfully.",
        "CLIENT_CREATE_FAILED": "Failed to create client."
    }

# class ClientController(APIView):
#     """
#     Controller for handling Client-related operations.
#     """
#     permission_classes = [AllowAny]

#     def get_exception_handler(self):
#         return custom_api_exception_handler

#     def handle_exception(self, exc):
#         """
#         Override the default exception handler to use our custom one.
#         """
#         return custom_api_exception_handler(exc, self.get_exception_handler_context())

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_client(request, *args, **kwargs):
    """
    Create a new client.
    """
    serializer = ClientCreateSerializer(data=request.data, context={'request': request})
    
    try:
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
        {
            "success": True,
            "message": CLIENT_MESSAGES["CLIENT_CREATED_SUCCESS"],
             "data": serializer.data
        },
        status=status.HTTP_201_CREATED
    )
    except AppException as exc:
        
        return Response({
            "success": False,
            "code": exc.code,
            "message" : settings.ERROR_MESSAGES.get(exc.code, {}).get("message", "An error occurred"),
            "data": {}
        }, status=status.HTTP_400_BAD_REQUEST)
    except Exception as exc:
        return Response(
        {
            "success": False,
            "message": CLIENT_MESSAGES["CLIENT_CREATE_FAILED"],
            "errors": str(exc)
        },
        status=status.HTTP_400_BAD_REQUEST
    )

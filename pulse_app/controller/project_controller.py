import json
import os

from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
#from pulse_app.utils.error_handling import build_response

from pulse_app.utils.project_response import build_project_response

#from pulse_app.utils.message_loader import get_project_message

from django.conf import settings
from pulse_app.utils.error_handling import custom_api_exception_handler, build_response

from pulse_app.serializers.project_create_serializer import ProjectCreateSerializer
#from pulse_app.utils.error_handling import custom_api_exception_handler

try:
    MESSAGES_PATH = os.path.join(
        settings.BASE_DIR,
        'pulse_app',
        'messages',
        'project_messages.json'
    )
    with open(MESSAGES_PATH, 'r') as f:
        PROJECT_MESSAGES = json.load(f)
except Exception:
    PROJECT_MESSAGES = {
        "PROJECT_CREATED_SUCCESS": "Project created successfully.",
        "PROJECT_CREATE_FAILED": "Failed to create project."
    }


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_project(request, org_id, client_id, user_id):

    serializer = ProjectCreateSerializer(
        data=request.data,
        context={
            "request": request,
            "org_id": org_id,
            "client_id": client_id,
            "user_id": user_id
        }
    )

    try:
        print("VALIDATING PROJECT DATA...")
        serializer.is_valid(raise_exception=True)
        
        # print("VALIDATED DATA:", serializer.validated_data)
        # print("ORG:", org_id, "CLIENT:", client_id, "USER:", user_id)

        project = serializer.save()
        print("PROJECT CREATED:", project.id, project.name)
        return build_project_response(
            "PROJECT-001",
            data={
                "projectId": str(project.id),
                "projectName": project.name
            }
        )


    except Exception as exc:
        print("\n REAL ERROR OCCURRED ")
        print(type(exc))
        print(str(exc))
        raise

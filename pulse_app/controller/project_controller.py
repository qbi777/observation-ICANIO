import json
import os

from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
#from pulse_app.utils.error_handling import build_response
from pulse_app.utils.exception_handler import AppException
from pulse_app.utils.project_response import build_project_response

#from pulse_app.utils.message_loader import get_project_message

from django.conf import settings
from pulse_app.utils.error_handling import custom_api_exception_handler, build_response

from pulse_app.serializers.project_create_serializer import ProjectCreateSerializer
#from pulse_app.utils.error_handling import custom_api_exception_handler


from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status
from pulse_app.model import Project
from pulse_app.serializers.project_detail_serializer import ProjectDetailSerializer

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status
from pulse_app.model import Project
from pulse_app.serializers.project_update_serializer import ProjectUpdateSerializer

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status

from pulse_app.model import Project
from pulse_app.serializers.project_dropdown_serializer import ProjectDropdownSerializer

try:
    MESSAGES_PATH = os.path.join(
        settings.BASE_DIR,
        'pulse_app',
        'message',
        'project_messages.json'
    )
    with open(MESSAGES_PATH, 'r') as f:
        PROJECT_MESSAGES = json.load(f)
except Exception:
    PROJECT_MESSAGES = {
        "PROJECT_CREATED_SUCCESS": "Project created successfully.",
        "PROJECT_CREATE_FAILED": "Failed to create project."
    }
# views/project_controller.py
from django.db import transaction
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from pulse_app.serializers.project_create_serializer import ProjectCreateSerializer
from pulse_app.utils.project_response import build_project_response  # assuming you have this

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
        with transaction.atomic():  # ensure atomic save
            serializer.is_valid(raise_exception=True)
            project = serializer.save()

            # Optional: create tech execution
            # create_tech_execution_for_project(project=project, user=request.user)
            return build_project_response(
                "PROJECT-001",  # must exist in your messages JSON
                data={"projectId": str(project.id), "projectName": project.name}
            )

        print("PROJECT CREATED:", project.id, project.name)
        return build_project_response(
            "PROJECT-VALIDATION-ERROR",
            errors=e.detail if hasattr(e, "detail") else str(e)
        )
    except AppException as ae:
        print("APP EXCEPTION:", ae.code)
        return Response(
            {
                "success": False,
                "code": ae.code,
                "message": settings.ERROR_MESSAGES.get(ae.code, {}).get("message", "An error occurred"),
                "data": {}
             },status=status.HTTP_400_BAD_REQUEST
        )

    except Exception as e:
        print("ERROR CREATING PROJECT:", str(e))
        return build_project_response("PROJECT-ERROR", errors=str(e))

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_project_detail(request, org_id, project_id):
    """
    Fetch project details for a specific project.
    URL: /org/<org_id>/projects/<project_id>
    """
    try:
        project = Project.objects.filter(
            id=project_id,
            organization_id=org_id,
            is_deleted=False
        ).first()

        if not project:
            return Response(
                {"status": False, "message": "Project not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        serializer = ProjectDetailSerializer(project)
        return Response(
            {"status": True, "message": "Project fetched successfully", "data": serializer.data},
            status=status.HTTP_200_OK
        )

    except Exception as e:
        print("ERROR:", e)
        return Response(
            {"status": False, "message": "Something went wrong"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )



@api_view(['PUT'])
@permission_classes([IsAuthenticated])
def update_project(request, org_id, client_id, user_id, project_id):
    """
    Update an existing project.
    """
    try:
        project = Project.objects.select_related(
            "project_type",
            "project_status",
            "client",
            "delivery_manager"
        ).prefetch_related(
            "resource_requirements__designation",
            "resource_requirements__currency"
        ).filter(
            id=project_id,
            client_id=client_id,
            organization_id=org_id,
            is_deleted=False
        ).first()

        if not project:
            return Response(
                {"status": False, "message": "Project not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        serializer = ProjectUpdateSerializer(
            instance=project,
            data=request.data,
            context={"org_id": org_id, "client_id": client_id, "user_id": user_id}
        )

        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response(
            {"status": True, "message": "Project updated successfully", "data": {"projectId": str(project.id)}},
            status=status.HTTP_200_OK
        )

    except Exception as e:
        print("ERROR:", e)
        return Response(
            {"status": False, "message": "Something went wrong"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
    

from pulse_app.service.dropdown_service import get_project_dropdown_service

@api_view(["GET"])
def get_project_dropdown(request, org_id, client_id):
    """
    Project dropdown API
    """
    data = get_project_dropdown_service(org_id, client_id)

    return Response({
        "status": True,
        "message": "Project dropdown fetched successfully",
        "data": data
    }, status=200)

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

from pulse_app.model import Project


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_project(request, org_id, client_id, user_id, project_id):
    """
    Soft delete project by setting is_deleted = True
    """

    try:
        project = Project.objects.filter(
            id=project_id,
            organization_id=org_id,
            client_id=client_id,
            is_deleted=False
        ).first()

        if not project:
            return Response(
                {"status": False, "message": "Project not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        project.is_deleted = True
        project.updated_by_id = user_id
        project.save(update_fields=["is_deleted", "updated_by"])

        return Response(
            {"status": True, "message": "Project deleted successfully"},
            status=status.HTTP_200_OK
        )

    except Exception as exc:
        print("PROJECT DELETE ERROR:", exc)
        return Response(
            {"status": False, "message": "Failed to delete project"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status

from pulse_app.model import Project
from pulse_app.serializers.project_hub_serializer import ProjectHubSerializer
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from pulse_app.service.project_service import get_projects_hub_service


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def get_projects_hub(request, org_id):

    result = get_projects_hub_service(request, org_id)
    return Response(result, status=200)

from pulse_app.service.dropdown_service import get_org_project_dropdown_service

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_org_project_dropdown(request, org_id):
    """
    Project dropdown API
    """
    data = get_org_project_dropdown_service(org_id)

    return Response({
        "status": True,
        "message": "Project dropdown fetched successfully",
        "data": data
    }, status=200)


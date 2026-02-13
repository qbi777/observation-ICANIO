import json
import os

from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny
#from pulse_app.utils.error_handling import build_response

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
@permission_classes([AllowAny])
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
        print("\n🔥 REAL ERROR OCCURRED 🔥")
        print(type(exc))
        print(str(exc))
        raise


@api_view(['GET'])
@permission_classes([AllowAny])
def get_project_detail(request, org_id, client_id, user_id, project_id):
    """
    Fetch project details for a specific project.
    URL: /org/<org_id>/client/<client_id>/users/<user_id>/projects/<project_id>
    """
    try:
        project = Project.objects.filter(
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
@permission_classes([AllowAny])
def update_project(request, org_id, client_id, user_id, project_id):
    """
    Update an existing project.
    """
    try:
        project = Project.objects.filter(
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
    

@api_view(['GET'])
@permission_classes([AllowAny])
def get_project_dropdown(request, org_id, client_id, user_id):
    """
    Project dropdown API
    """

    try:
        projects = Project.objects.filter(
            organisation_id=org_id,
            client_id=client_id,
            is_active=True,
            is_deleted=False
        ).order_by('name')

        serializer = ProjectDropdownSerializer(projects, many=True)

        return Response(
            {
                "status": True,
                "message": "Project dropdown fetched successfully",
                "data": serializer.data
            },
            status=status.HTTP_200_OK
        )

    except Exception as exc:
        print("PROJECT DROPDOWN ERROR:", exc)
        return Response(
            {
                "status": False,
                "message": "Failed to fetch project dropdown"
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status

from pulse_app.model import Project


@api_view(['DELETE'])
@permission_classes([AllowAny])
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


@api_view(['GET'])
@permission_classes([AllowAny])
def get_projects_hub(request, org_id):
    """
    Projects Hub Dashboard API
    """

    try:
        projects = Project.objects.select_related(
            "client", "project_status"
        ).filter(
            organization_id=org_id,
            is_deleted=False,
            is_active=True
        ).order_by("created_at")

        response_data = []

        for project in projects:
            technical, execution, devops, consolidated = (
                ProjectHubSerializer.generate_scores()
            )

            response_data.append({
                "project_id": project.id,
                "project_name": project.name,

                "client_id": project.client.id if project.client else None,
                "client_name": project.client.name if project.client else None,

                "technical": technical,
                "execution": execution,
                "devops": devops,
                "consolidated": consolidated,

                "status": project.project_status.name if project.project_status else None
            })

        return Response({
            "status": True,
            "message": "Projects fetched successfully",
            "data": response_data
        }, status=status.HTTP_200_OK)

    except Exception as exc:
        print("PROJECT HUB ERROR:", exc)
        return Response({
            "status": False,
            "message": "Failed to fetch projects"
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

from rest_framework.decorators import api_view
from rest_framework.response import Response
from pulse_app.service.project_service import get_projects_hub_service


@api_view(["GET"])
def get_projects_hub(request, org_id):
    """
    Projects Hub API (Search + Filter + Pagination)
    """
    result = get_projects_hub_service(request, org_id)
    return Response(result, status=200)
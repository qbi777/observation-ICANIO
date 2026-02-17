from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from django.shortcuts import get_object_or_404

from pulse_app.model.project import Project
from pulse_app.model.project_reviewer import ProjectReviewer


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_add_reviewer(request, project_id):
    """
    GET API to fetch reviewer details for Add Reviewer page.
    If reviewer exists → return saved values.
    If not → return empty fields.
    """

    # Get Project
    project = get_object_or_404(Project, id=project_id)

    try:
        reviewer = ProjectReviewer.objects.get(project=project)

        response_data = {
            "project_name": project.name,
            "due_date": project.end_date if project.end_date else "",
            "tech_execution_reviewer": reviewer.tech_execution.id if reviewer.tech_execution else "",
            "project_execution_reviewer": reviewer.project_execution.id if reviewer.project_execution else "",
            "devops_reviewer": reviewer.devops.id if reviewer.devops else "",
        }

    except ProjectReviewer.DoesNotExist:
        response_data = {
            "project_name": project.name,
            "due_date": project.end_date if project.end_date else "",
            "tech_execution_reviewer": "",
            "project_execution_reviewer": "",
            "devops_reviewer": "",
        }

    return Response(
        {
            "success": True,
            "message": "Reviewer fetched successfully",
            "data": response_data
        },
        status=status.HTTP_200_OK
    )
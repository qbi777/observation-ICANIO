from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from pulse_app.model import ProjectReviewer, Project, User
from pulse_app.serializers.project_reviewer_serializer import ProjectReviewerSerializer

@api_view(['POST'])
@permission_classes([IsAuthenticated])  # later change to IsAuthenticated
def add_or_update_reviewer(request, project_id):

    try:
        project = Project.objects.get(id=project_id, is_deleted=False)
    except Project.DoesNotExist:
        return Response(
            {"success": False, "message": "Project not found"},
            status=status.HTTP_404_NOT_FOUND
        )

    data = request.data
    action_user = User.objects.get(id=data.get("user_id"))

    try:
        tech_user = User.objects.get(id=data.get("tech_execution_reviewer"), is_deleted=False)
        project_user = User.objects.get(id=data.get("project_execution_reviewer"), is_deleted=False)
        devops_user = User.objects.get(id=data.get("devops_reviewer"), is_deleted=False)
    except User.DoesNotExist:
        return Response(
            {"success": False, "message": "One or more reviewers not found"},
            status=status.HTTP_404_NOT_FOUND
        )

    reviewer_obj, created = ProjectReviewer.objects.update_or_create(
        project=project,
        defaults={
            "tech_execution": tech_user,
            "project_execution": project_user,
            "devops": devops_user,
            "updated_by": action_user,
        }
    )

    if created:
        reviewer_obj.created_by = action_user
        reviewer_obj.save(update_fields=["created_by"])

    serializer = ProjectReviewerSerializer(reviewer_obj)

    return Response({
        "success": True,
        "message": "Reviewer added successfully" if created else "Reviewer updated successfully",
        "data": serializer.data
    }, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.model.project import Project
from pulse_app.serializers.tech_execution_project_review_serializer import (
    TechExecutionProjectReviewSerializer
)
from pulse_app.utils.project_response import build_project_response


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_or_update_tech_execution_review(request, org_id, user_id, project_id):

    try:
        with transaction.atomic():

            # ✅ Ensure project exists and belongs to org
            project = get_object_or_404(
                Project,
                id=project_id,
                organization_id=org_id,
                is_deleted=False
            )

            serializer = TechExecutionProjectReviewSerializer(
                data=request.data,
                context={
                    "request": request,
                    "project": project
                }
            )

            serializer.is_valid(raise_exception=True)
            review = serializer.save()

            return build_project_response(
                "TECH-REVIEW-001",
                data={
                    "projectId": str(review.project.id),
                    "metricId": str(review.master_metric.id),
                    "score": review.score,
                    "scorePercentage": review.score_percentage
                }
            )

    except Exception as e:
        import traceback
        traceback.print_exc()
        raise e
# pulse_app/controller/get_consolidation.py

from datetime import datetime

from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pulse_app.model.project import Project
from pulse_app.model.project_consolidation import ProjectConsolidation
from pulse_app.serializers.project_consolidation_serializer import ProjectConsolidationSerializer
from pulse_app.service.consolidation_service import upsert_consolidation


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_consolidation(request, org_id, project_id):
    """
    GET /api/v1/org/<uuid:org_id>/projects/<uuid:project_id>/consolidation
    Optional query param: ?month=January  (defaults to current month)

    - Auto-calculates and upserts consolidation scores for the given month
    - Returns the consolidation record with colour-coded status per section
    """
    project = get_object_or_404(Project, id=project_id, is_deleted=False)

    month = request.query_params.get("month", datetime.now().strftime("%B"))

    # Auto-calculate and upsert scores for this project + month
    consolidation = upsert_consolidation(
        project=project,
        org_id=org_id,
        month=month,
    )

    serializer = ProjectConsolidationSerializer(consolidation)

    return Response({
        "success":      True,
        "org_id":       str(org_id),
        "project_id":   str(project.id),
        "project_name": project.name,
        "month":        month,
        "data":         serializer.data
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_org_consolidation(request, org_id):
    """
    GET /api/v1/org/<uuid:org_id>/consolidation
    Optional query param: ?month=January  (defaults to current month)

    Returns consolidation for ALL projects under the org for the given month.
    This powers the table view showing all projects in one screen.
    Auto-calculates scores for any project that doesn't have a record yet.
    """
    month = request.query_params.get("month", datetime.now().strftime("%B"))

    projects = Project.objects.filter(
        organization_id=org_id,
        is_deleted=False
    )

    results = []

    for project in projects:
        # Auto-calculate and upsert for each project
        consolidation = upsert_consolidation(
            project=project,
            org_id=org_id,
            month=month,
        )
        serializer = ProjectConsolidationSerializer(consolidation)
        results.append({
            "project_id":   str(project.id),
            "project_name": project.name,
            **serializer.data
        })

    return Response({
        "success":  True,
        "org_id":   str(org_id),
        "month":    month,
        "data":     results
    })
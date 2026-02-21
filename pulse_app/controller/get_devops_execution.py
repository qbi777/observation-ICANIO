from datetime import datetime
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pulse_app.model.project import Project
from pulse_app.model.devops_models import Checklist, DevOpsReview
from pulse_app.model.project_reviewer import ProjectReviewer
from pulse_app.utils.initialize_devops_execution_reviews import initialize_devops_execution_reviews


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_devops_execution(request, org_id, project_id):
    """
    GET /api/v1/org/<uuid:org_id>/projects/<uuid:project_id>/devops-execution
    Optional query param: ?month=January  (defaults to current month)

    - Auto-initializes review rows for this project + month
    - Reviewer sourced from ProjectReviewer.devops
    - Returns all checklists -> audit items -> reviews for the given month
    """
    project = get_object_or_404(Project, id=project_id, is_deleted=False)

    # ── Resolve month ─────────────────────────────────────────────────────────
    month = request.query_params.get("month", datetime.now().strftime("%B"))

    # ── Auto-initialize missing review rows for this project + month ──────────
    initialize_devops_execution_reviews(project, org_id, month)

    # ── Reviewer from ProjectReviewer.devops ──────────────────────────────────
    project_reviewer = ProjectReviewer.objects.filter(
        project=project
    ).select_related("devops").first()

    if project_reviewer and project_reviewer.devops:
        reviewer = project_reviewer.devops
        reviewer_data = {
            "id":   str(reviewer.id),
            "name": f"{reviewer.first_name} {reviewer.last_name}".strip()
        }
    else:
        reviewer_data = None

    # ── Checklists ────────────────────────────────────────────────────────────
    checklists = Checklist.objects.filter(
        org_id=org_id,
        is_deleted=False
    ).order_by("created_at")

    data               = []
    total_actual_score = 0.0
    overall_max        = 0.0

    for checklist in checklists:
        reviews = DevOpsReview.objects.filter(
            project=project,
            checklist=checklist,
            month=month
        ).order_by("created_at")

        checklist_actual = sum(r.actual_score for r in reviews)
        max_score        = checklist.scores
        score_percent    = round((checklist_actual / max_score) * 100, 2) if max_score else 0

        total_actual_score += checklist_actual
        overall_max        += max_score

        audit_items = []
        for review in reviews:
            audit_items.append({
                "id":           str(review.id),
                "audit_item":   review.audit_item,
                "status":       review.status,
                "actual_score": review.actual_score,
                "max_score":    max_score,
                "comment":      review.comment,
            })

        data.append({
            "id":                 str(checklist.id),
            "checklist":          checklist.checklist,
            "max_score":          max_score,
            "total_actual_score": round(checklist_actual, 2),
            "score_percentage":   score_percent,
            "audit_items":        audit_items,
        })

    return Response({
        "success":             True,
        "org_id":              str(org_id),
        "project_id":          str(project.id),
        "project_name":        project.name,
        "month":               month,
        "reviewer":            reviewer_data,
        "total_actual_score":  round(total_actual_score, 2),
        "overall_max_score":   overall_max,
        "overall_percentage":  round((total_actual_score / overall_max) * 100, 2) if overall_max else 0,
        "data":                data
    })
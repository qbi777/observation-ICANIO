from datetime import datetime
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pulse_app.model.project import Project
from pulse_app.model.project_execution_models import (
    ProjectExecutionCategory,
    ProjectExecutionOutcome,
    ProjectExecutionSubOutcome,
    ProjectExecutionReview,
)
from pulse_app.model.project_reviewer import ProjectReviewer
from pulse_app.utils.initialize_project_execution_reviews import initialize_project_execution_reviews


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_project_execution(request, org_id, project_id):
    """
    GET /api/v1/org/<uuid:org_id>/projects/<uuid:project_id>/project-execution
    Optional query param: ?month=January  (defaults to current month)

    - Auto-initializes review rows for this project + month
    - Reviewer sourced from ProjectReviewer.project_execution
    - Returns all categories -> outcomes -> sub_outcomes -> reviews for the given month
    """
    project = get_object_or_404(Project, id=project_id, is_deleted=False)

    # ── Resolve month ─────────────────────────────────────────────────────────
    month = request.query_params.get("month", datetime.now().strftime("%B"))

    # ── Auto-initialize missing review rows for this project + month ──────────
    initialize_project_execution_reviews(project, org_id, month)

    # ── Reviewer from ProjectReviewer.project_execution ───────────────────────
    project_reviewer = ProjectReviewer.objects.filter(
        project=project
    ).select_related("project_execution").first()

    if project_reviewer and project_reviewer.project_execution:
        reviewer = project_reviewer.project_execution
        reviewer_data = {
            "id":   str(reviewer.id),
            "name": f"{reviewer.first_name} {reviewer.last_name}".strip()
        }
    else:
        reviewer_data = None

    # ── Categories ────────────────────────────────────────────────────────────
    categories = ProjectExecutionCategory.objects.filter(
        org_id=org_id,
        is_deleted=False
    ).order_by("created_at")

    data        = []
    total_score = 0.0

    for category in categories:
        outcomes = ProjectExecutionOutcome.objects.filter(
            category=category,
            is_deleted=False
        ).order_by("created_at")

        outcomes_data = []

        for outcome in outcomes:
            outcome_review = ProjectExecutionReview.objects.filter(
                project=project,
                category=category,
                outcome=outcome,
                sub_outcome__isnull=True,
                month=month
            ).first()

            if outcome_review and outcome_review.score is not None:
                total_score += float(outcome_review.score)

            sub_outcomes = ProjectExecutionSubOutcome.objects.filter(
                outcome=outcome,
                is_deleted=False
            ).order_by("created_at")

            sub_outcomes_data = []

            for sub in sub_outcomes:
                sub_review = ProjectExecutionReview.objects.filter(
                    project=project,
                    category=category,
                    outcome=outcome,
                    sub_outcome=sub,
                    month=month
                ).first()

                if sub_review and sub_review.score is not None:
                    total_score += float(sub_review.score)

                sub_outcomes_data.append({
                    "id":                str(sub.id),
                    "name":              sub.name,
                    "weight_percentage": float(sub.weight_percentage),
                    "review": {
                        "id":             str(sub_review.id) if sub_review else None,
                        "status":         sub_review.status if sub_review else None,
                        "score":          float(sub_review.score) if sub_review else None,
                        "weighted_score": float(sub_review.weighted_score) if sub_review else None,
                        "comments":       sub_review.comments if sub_review else None,
                    }
                })

            outcomes_data.append({
                "id":                str(outcome.id),
                "name":              outcome.name,
                "weight_percentage": float(outcome.weight_percentage),
                "review": {
                    "id":             str(outcome_review.id) if outcome_review else None,
                    "status":         outcome_review.status if outcome_review else None,
                    "score":          float(outcome_review.score) if outcome_review else None,
                    "weighted_score": float(outcome_review.weighted_score) if outcome_review else None,
                    "comments":       outcome_review.comments if outcome_review else None,
                },
                "sub_outcomes": sub_outcomes_data
            })

        data.append({
            "id":                str(category.id),
            "name":              category.name,
            "weight_percentage": float(category.weight_percentage),
            "outcomes":          outcomes_data
        })

    return Response({
        "success":      True,
        "org_id":       str(org_id),
        "project_id":   str(project.id),
        "project_name": project.name,
        "month":        month,
        "reviewer":     reviewer_data,
        "total_score":  round(total_score, 2),
        "data":         data
    })
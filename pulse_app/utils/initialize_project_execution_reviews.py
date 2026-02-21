"""
pulse_app/utils/initialize_project_execution_reviews.py

Called from get_project_execution GET handler.
- Looks up reviewer from ProjectReviewer.project_execution for this project
- Creates ProjectExecutionReview rows for the given project + month
- One set of rows per month — never overwrites existing ones
"""

from pulse_app.model.project_execution_models import (
    ProjectExecutionCategory,
    ProjectExecutionOutcome,
    ProjectExecutionSubOutcome,
    ProjectExecutionReview,
)
from pulse_app.model.project_reviewer import ProjectReviewer


def initialize_project_execution_reviews(project, org_id, month):
    """
    Ensures a full set of ProjectExecutionReview rows exist
    for the given project + month. Skips rows that already exist.
    Returns count of newly created rows.
    """
    created_count = 0

    # ── Get reviewer from ProjectReviewer table ───────────────────────────────
    project_reviewer = ProjectReviewer.objects.filter(
        project=project
    ).select_related("project_execution").first()

    reviewer = project_reviewer.project_execution if project_reviewer else None

    # ── Create missing review rows for this month ─────────────────────────────
    categories = ProjectExecutionCategory.objects.filter(
        org_id=org_id,
        is_deleted=False
    ).prefetch_related("outcomes__sub_outcomes")

    for category in categories:
        for outcome in category.outcomes.filter(is_deleted=False):

            sub_outcomes = ProjectExecutionSubOutcome.objects.filter(
                outcome=outcome,
                is_deleted=False
            )

            if sub_outcomes.exists():
                # One review row per sub_outcome per month
                for sub in sub_outcomes:
                    _, created = ProjectExecutionReview.objects.get_or_create(
                        project=project,
                        category=category,
                        outcome=outcome,
                        sub_outcome=sub,
                        month=month,
                        defaults={
                            "org_id":         org_id,
                            "reviewer":       reviewer,
                            "status":         None,
                            "score":          0,
                            "weighted_score": 0,
                            "comments":       None,
                        }
                    )
                    if created:
                        created_count += 1
            else:
                # One review row for the outcome itself per month
                _, created = ProjectExecutionReview.objects.get_or_create(
                    project=project,
                    category=category,
                    outcome=outcome,
                    sub_outcome=None,
                    month=month,
                    defaults={
                        "org_id":         org_id,
                        "reviewer":       reviewer,
                        "status":         None,
                        "score":          0,
                        "weighted_score": 0,
                        "comments":       None,
                    }
                )
                if created:
                    created_count += 1

    return created_count
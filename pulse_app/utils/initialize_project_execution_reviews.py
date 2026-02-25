# pulse_app/utils/initialize_project_execution_reviews.py

from datetime import datetime
from pulse_app.model.project_execution_models import (
    ProjectExecutionCategory,
    ProjectExecutionOutcome,
    ProjectExecutionSubOutcome,
    ProjectExecutionReview,
)
from pulse_app.model.project_review_cycle import ProjectReviewCycle
from pulse_app.model.project_reviewer import ProjectReviewer


def initialize_project_execution_reviews(project, org_id, month, year=None):
    if year is None:
        year = datetime.now().year

    created_count = 0

    # ── Reviewer: project_execution_id from ProjectReviewer ───────────────────
    project_reviewer = ProjectReviewer.objects.filter(
        project=project
    ).select_related("project_execution").first()

    reviewer      = project_reviewer.project_execution if project_reviewer else None
    reviewer_name = None
    reviewer_id   = None
    if reviewer:
        reviewer_name = f"{reviewer.first_name} {reviewer.last_name}".strip()
        reviewer_id   = reviewer.id

    # ── Categories ────────────────────────────────────────────────────────────
    categories = ProjectExecutionCategory.objects.filter(
        org_id=org_id,
        is_deleted=False
    ).prefetch_related("outcomes__sub_outcomes")

    for category in categories:
        for outcome in category.outcomes.filter(is_deleted=False):
            sub_outcomes = ProjectExecutionSubOutcome.objects.filter(
                outcome=outcome, is_deleted=False
            )

            if sub_outcomes.exists():
                for sub in sub_outcomes:
                    _, created = ProjectExecutionReview.objects.get_or_create(
                        project=project,
                        category=category,
                        outcome=outcome,
                        sub_outcome=sub,
                        month=month,
                        year=year,
                        defaults={
                            "org_id":         org_id,
                            "reviewer_id":    reviewer_id,   # ← project_execution_id
                            "status":         None,
                            "score":          0,
                            "weighted_score": 0,
                            "comments":       None,
                        }
                    )
                    if created:
                        created_count += 1
            else:
                _, created = ProjectExecutionReview.objects.get_or_create(
                    project=project,
                    category=category,
                    outcome=outcome,
                    sub_outcome=None,
                    month=month,
                    year=year,
                    defaults={
                        "org_id":         org_id,
                        "reviewer_id":    reviewer_id,   # ← project_execution_id
                        "status":         None,
                        "score":          0,
                        "weighted_score": 0,
                        "comments":       None,
                    }
                )
                if created:
                    created_count += 1

    # ── ProjectReviewCycle — reviewer = project_execution_id ──────────────────
    cycle, created = ProjectReviewCycle.objects.get_or_create(
        project=project,
        review_type="project",
        month=month,
        year=year,
        defaults={
            "org_id":        org_id,
            "status":        "pending",
            "reviewer_id":   reviewer_id,   # ← project_execution_id
            "reviewer_name": reviewer_name,
        }
    )

    if not created and not cycle.reviewer_id and reviewer_id:
        cycle.reviewer_id   = reviewer_id
        cycle.reviewer_name = reviewer_name
        cycle.save(update_fields=["reviewer_id", "reviewer_name", "updated_at"])

    return created_count
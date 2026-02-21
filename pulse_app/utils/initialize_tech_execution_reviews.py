"""
pulse_app/utils/initialize_tech_execution_reviews.py

Called from get_project_tech_execution GET handler.
- Looks up reviewer from ProjectReviewer.tech_execution for this project
- Creates TechExecutionProjectReview rows for the given project + month
- One set of rows per month — never overwrites existing ones
"""

from datetime import datetime
from pulse_app.model.tech_execution_master_category import TechExecutionMasterCategory
from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview
from pulse_app.model.project_reviewer import ProjectReviewer


def initialize_tech_execution_reviews(project, org_id, month):
    """
    Ensures a full set of TechExecutionProjectReview rows exist
    for the given project + month. Skips rows that already exist.
    Returns count of newly created rows.
    """
    created_count = 0

    # ── Get reviewer from ProjectReviewer table ───────────────────────────────
    project_reviewer = ProjectReviewer.objects.filter(
        project=project
    ).select_related("tech_execution").first()

    reviewer = project_reviewer.tech_execution if project_reviewer else None

    # ── Create missing review rows for this month ─────────────────────────────
    categories = TechExecutionMasterCategory.objects.filter(
        is_deleted=False,
        metrics__is_deleted=False
    ).distinct().prefetch_related("metrics")

    for category in categories:
        for metric in category.metrics.filter(is_deleted=False):
            _, created = TechExecutionProjectReview.objects.get_or_create(
                project=project,
                master_metric=metric,
                month=month,
                defaults={
                    "org_id":           org_id,
                    "score":            0,
                    "score_percentage": 0,
                    "comments":         None,
                    "reviewer":         reviewer,
                    "created_by":       None,
                    "updated_by":       None,
                    "is_deleted":       False,
                }
            )
            if created:
                created_count += 1

    return created_count
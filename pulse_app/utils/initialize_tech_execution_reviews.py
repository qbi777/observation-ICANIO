# pulse_app/utils/initialize_tech_execution_reviews.py

from datetime import datetime
from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric
from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview
from pulse_app.model.project_review_cycle import ProjectReviewCycle
from pulse_app.model.project_reviewer import ProjectReviewer


def initialize_tech_execution_reviews(project, org_id, month=None, year=None):
    if month is None:
        month = datetime.now().strftime("%B")
    if year is None:
        year = datetime.now().year

    # ── Reviewer: tech_execution_id from ProjectReviewer ─────────────────────
    project_reviewer = ProjectReviewer.objects.filter(
        project=project
    ).select_related("tech_execution").first()

    reviewer      = project_reviewer.tech_execution if project_reviewer else None
    reviewer_name = None
    reviewer_id   = None
    if reviewer:
        reviewer_name = f"{reviewer.first_name} {reviewer.last_name}".strip()
        reviewer_id   = reviewer.id

    # ── Get all active metrics ────────────────────────────────────────────────
    metrics = TechExecutionMasterMetric.objects.filter(is_deleted=False)

    existing_metric_ids = set(
        TechExecutionProjectReview.objects.filter(
            project=project,
            month=month,
            year=year,
            is_deleted=False
        ).values_list("master_metric_id", flat=True)
    )

    to_create = [
        TechExecutionProjectReview(
            project=project,
            master_metric=metric,
            master_metric_name=metric.sub_category,
            org_id=org_id,
            month=month,
            year=year,
            reviewer_id=reviewer_id,   # ← tech_execution_id
            score=0,
            score_percentage=0,
        )
        for metric in metrics
        if metric.id not in existing_metric_ids
    ]
    if to_create:
        TechExecutionProjectReview.objects.bulk_create(to_create)

    # ── ProjectReviewCycle — reviewer = tech_execution_id ─────────────────────
    cycle, created = ProjectReviewCycle.objects.get_or_create(
        project=project,
        review_type="tech",
        month=month,
        year=year,
        defaults={
            "org_id":        org_id,
            "status":        "pending",
            "reviewer_id":   reviewer_id,   # ← tech_execution_id
            "reviewer_name": reviewer_name,
        }
    )

    # If reviewer was assigned after cycle was created, backfill it
    if not created and not cycle.reviewer_id and reviewer_id:
        cycle.reviewer_id   = reviewer_id
        cycle.reviewer_name = reviewer_name
        cycle.save(update_fields=["reviewer_id", "reviewer_name", "updated_at"])

    return reviewer_id
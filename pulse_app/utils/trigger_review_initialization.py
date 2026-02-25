# pulse_app/utils/trigger_review_initialization.py
"""
Shared utility — the ONE trigger point for creating review rows.

Called ONLY from PUT (first edit) — never from GET.

Flow:
  PUT request arrives
    → check ProjectReviewCycle for (project, review_type, month, year)
    → if cycle NOT found → this is first edit for this project+month+year
        → create ALL review rows (bulk) for the relevant type
        → create cycle entry (status = in_progress)
    → if cycle already exists → rows already exist, just proceed with save
    → save the actual score/status the reviewer submitted
"""

from datetime import datetime
from decimal import Decimal

from pulse_app.model.project_review_cycle import ProjectReviewCycle
from pulse_app.model.project_reviewer import ProjectReviewer


# ─────────────────────────────────────────────────────────────────────────────
# INTERNAL helpers — one per execution type
# ─────────────────────────────────────────────────────────────────────────────

def _init_tech_reviews(project, org_id, month, year, reviewer):
    from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric
    from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview

    metrics = TechExecutionMasterMetric.objects.filter(is_deleted=False)

    existing = set(
        TechExecutionProjectReview.objects.filter(
            project=project, month=month, year=year
        ).values_list("master_metric_id", flat=True)
    )

    to_create = [
        TechExecutionProjectReview(
            project=project,
            master_metric=metric,
            org_id=org_id,
            month=month,
            year=year,
            reviewer=reviewer,
            score=0,
            score_percentage=0,
        )
        for metric in metrics
        if metric.id not in existing
    ]
    if to_create:
        TechExecutionProjectReview.objects.bulk_create(to_create)


def _init_project_reviews(project, org_id, month, year, reviewer):
    from pulse_app.model.project_execution_models import (
        ProjectExecutionCategory,
        ProjectExecutionOutcome,
        ProjectExecutionSubOutcome,
        ProjectExecutionReview,
    )

    categories = ProjectExecutionCategory.objects.filter(
        org_id=org_id, is_deleted=False
    ).prefetch_related("outcomes__sub_outcomes")

    for category in categories:
        for outcome in category.outcomes.filter(is_deleted=False):
            sub_outcomes = ProjectExecutionSubOutcome.objects.filter(
                outcome=outcome, is_deleted=False
            )
            if sub_outcomes.exists():
                for sub in sub_outcomes:
                    ProjectExecutionReview.objects.get_or_create(
                        project=project,
                        category=category,
                        outcome=outcome,
                        sub_outcome=sub,
                        month=month,
                        year=year,
                        defaults={
                            "org_id":         org_id,
                            "reviewer":       reviewer,
                            "status":         None,
                            "score":          0,
                            "weighted_score": 0,
                            "comments":       None,
                        }
                    )
            else:
                ProjectExecutionReview.objects.get_or_create(
                    project=project,
                    category=category,
                    outcome=outcome,
                    sub_outcome=None,
                    month=month,
                    year=year,
                    defaults={
                        "org_id":         org_id,
                        "reviewer":       reviewer,
                        "status":         None,
                        "score":          0,
                        "weighted_score": 0,
                        "comments":       None,
                    }
                )


def _init_devops_reviews(project, org_id, month, year, reviewer):
    from pulse_app.model.devops_models import Checklist, DevOpsReview, DevOpsAuditItemMaster

    checklists = Checklist.objects.filter(org_id=org_id, is_deleted=False)

    for checklist in checklists:
        # Read audit items from master table (no project attached)
        master_items = DevOpsAuditItemMaster.objects.filter(
            checklist=checklist, is_deleted=False
        ).values_list("audit_item", flat=True)

        existing = set(
            DevOpsReview.objects.filter(
                checklist=checklist, project=project, month=month, year=year
            ).values_list("audit_item", flat=True)
        )

        for audit_item in master_items:
            if audit_item not in existing:
                DevOpsReview.objects.create(
                    project=project,
                    checklist=checklist,
                    org_id=org_id,
                    audit_item=audit_item,
                    month=month,
                    year=year,
                    reviewer=reviewer,
                    status=None,
                    actual_score=0,
                    comment=None,
                    created_by=None,
                    updated_by=None,
                )


# ─────────────────────────────────────────────────────────────────────────────
# PUBLIC — called from every PUT controller
# ─────────────────────────────────────────────────────────────────────────────

REVIEW_TYPE_MAP = {
    "tech":    ("tech_execution",    _init_tech_reviews),
    "project": ("project_execution", _init_project_reviews),
    "devops":  ("devops",            _init_devops_reviews),
}


def ensure_review_initialized(project, org_id, review_type, month, year):
    """
    Called at the start of every PUT (tech/project/devops review).

    1. Checks if ProjectReviewCycle exists for this project+type+month+year.
    2. If NOT → first edit ever for this project:
         - Creates ALL review rows (bulk, empty) for this type
         - Creates cycle entry (status = in_progress)
    3. If YES → rows already exist, nothing to do.

    Returns: (cycle, was_just_initialized: bool)
    """
    # Check cycle first
    cycle = ProjectReviewCycle.objects.filter(
        project=project,
        review_type=review_type,
        month=month,
        year=year,
    ).first()

    if cycle:
        # Already initialized — nothing to do
        return cycle, False

    # ── First edit: initialize everything ────────────────────────────────────

    # Get reviewer for this type
    reviewer_field, init_fn = REVIEW_TYPE_MAP[review_type]
    try:
        from pulse_app.model.project_reviewer import ProjectReviewer
        project_reviewer = ProjectReviewer.objects.filter(
            project=project
        ).select_related(reviewer_field).first()
        reviewer = getattr(project_reviewer, reviewer_field, None) if project_reviewer else None
    except Exception:
        reviewer = None

    # Create all review rows (empty)
    init_fn(project, org_id, month, year, reviewer)

    # Create cycle entry
    reviewer_name = None
    if reviewer:
        reviewer_name = f"{reviewer.first_name} {reviewer.last_name}".strip()

    cycle = ProjectReviewCycle.objects.create(
        project=project,
        org_id=org_id,
        review_type=review_type,
        month=month,
        year=year,
        status="in_progress",
        reviewer=reviewer,
        reviewer_name=reviewer_name,
    )

    return cycle, True
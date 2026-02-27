# pulse_app/utils/trigger_review_initialization.py
"""
Single trigger utility — called from every review POST (first or subsequent).

On first call for a project+month+year+type:
  - Creates ALL review rows (bulk/get_or_create)
  - Each row captures a SNAPSHOT of the master data at this moment
  - Creates ProjectReviewCycle entry (status = in_progress)

On subsequent calls:
  - Cycle already exists → skip immediately, return

Snapshot philosophy:
  Review rows store a copy of the master names/values at creation time.
  If the org later renames a category, changes metric_percentage, deletes
  a checklist — old review rows still show what was configured at the
  time of THAT review. Only new projects in future months see the changes.
"""

from pulse_app.model.project_review_cycle import ProjectReviewCycle


# ─────────────────────────────────────────────────────────────────────────────
# Tech Execution initializer
# ─────────────────────────────────────────────────────────────────────────────

def _init_tech_reviews(project, org_id, month, year, reviewer):
    from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric
    from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview

    metrics = TechExecutionMasterMetric.objects.filter(
        is_deleted=False
    ).select_related("category")  # needed for snapshot_category_name

    existing = set(
        TechExecutionProjectReview.objects.filter(
            project=project, month=month, year=year
        ).values_list("master_metric_id", flat=True)
    )

    to_create = []
    for metric in metrics:
        if metric.id in existing:
            continue
        to_create.append(
            TechExecutionProjectReview(
                project=project,
                master_metric=metric,
                org_id=org_id,
                month=month,
                year=year,
                reviewer=reviewer,
                score=0,
                score_percentage=0,

                # ── Snapshot: copied from master at row creation time ──────────
                snapshot_category_name=metric.category.name if metric.category else None,
                snapshot_sub_category=metric.sub_category,
                snapshot_metric_percentage=metric.metric_percentage,
                snapshot_scoring_criteria=metric.scoring_criteria,
            )
        )

    if to_create:
        TechExecutionProjectReview.objects.bulk_create(to_create)


# ─────────────────────────────────────────────────────────────────────────────
# Project Execution initializer
# ─────────────────────────────────────────────────────────────────────────────

def _init_project_reviews(project, org_id, month, year, reviewer):
    from pulse_app.model.project_execution_models import (
        ProjectExecutionCategory,
        ProjectExecutionOutcome,
        ProjectExecutionSubOutcome,
        ProjectExecutionReview,
    )

    categories = ProjectExecutionCategory.objects.filter(
        org_id=org_id, is_deleted=False
    )

    for category in categories:
        outcomes = ProjectExecutionOutcome.objects.filter(
            category=category, is_deleted=False
        )
        for outcome in outcomes:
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
                            # ── Snapshot ─────────────────────────────────────
                            "snapshot_category_name":    category.name,
                            "snapshot_outcome_name":     outcome.name,
                            "snapshot_sub_outcome_name": sub.name,
                            # weight from sub_outcome when it exists
                            "snapshot_weight_percentage": sub.weight_percentage,
                        }
                    )
            else:
                # No sub-outcomes — outcome is the leaf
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
                        # ── Snapshot ─────────────────────────────────────────
                        "snapshot_category_name":    category.name,
                        "snapshot_outcome_name":     outcome.name,
                        "snapshot_sub_outcome_name": None,
                        # weight from outcome when no sub-outcomes
                        "snapshot_weight_percentage": outcome.weight_percentage,
                    }
                )


# ─────────────────────────────────────────────────────────────────────────────
# DevOps initializer
# ─────────────────────────────────────────────────────────────────────────────

def _init_devops_reviews(project, org_id, month, year, reviewer):
    from pulse_app.model.devops_models import Checklist, DevOpsReview, DevOpsAuditItemMaster

    checklists = Checklist.objects.filter(org_id=org_id, is_deleted=False)

    for checklist in checklists:
        master_items = DevOpsAuditItemMaster.objects.filter(
            checklist=checklist, is_deleted=False
        ).values_list("audit_item", flat=True)

        existing = set(
            DevOpsReview.objects.filter(
                checklist=checklist, project=project, month=month, year=year
            ).values_list("audit_item", flat=True)
        )

        for audit_item in master_items:
            if audit_item in existing:
                continue

            DevOpsReview.objects.create(
                project=project,
                checklist=checklist,
                org_id=org_id,
                audit_item=audit_item,   # already a text field — already denormalized
                month=month,
                year=year,
                reviewer=reviewer,
                status=None,
                actual_score=0,
                comment=None,
                created_by=None,
                updated_by=None,

                # ── Snapshot ──────────────────────────────────────────────────
                snapshot_checklist_name=checklist.checklist,
                snapshot_max_score=float(checklist.scores) if checklist.scores else 0.0,
            )


# ─────────────────────────────────────────────────────────────────────────────
# Dispatcher
# ─────────────────────────────────────────────────────────────────────────────

REVIEW_TYPE_MAP = {
    "tech":    ("tech_execution",    _init_tech_reviews),
    "project": ("project_execution", _init_project_reviews),
    "devops":  ("devops",            _init_devops_reviews),
}


# ─────────────────────────────────────────────────────────────────────────────
# PUBLIC — called from every review POST controller
# ─────────────────────────────────────────────────────────────────────────────

def ensure_review_initialized(project, org_id, review_type, month, year):
    """
    Idempotent — safe to call on every POST.

    First call  → create all rows (with snapshots) + create cycle
    Later calls → cycle exists → return immediately, do nothing

    Returns: (cycle, was_just_initialized: bool)
    """
    cycle = ProjectReviewCycle.objects.filter(
        project=project,
        review_type=review_type,
        month=month,
        year=year,
    ).first()

    if cycle:
        return cycle, False  # Already done

    # ── First call: resolve reviewer, run initializer, create cycle ───────────
    reviewer_field, init_fn = REVIEW_TYPE_MAP[review_type]

    try:
        from pulse_app.model.project_reviewer import ProjectReviewer
        project_reviewer = ProjectReviewer.objects.filter(
            project=project
        ).select_related(reviewer_field).first()
        reviewer = getattr(project_reviewer, reviewer_field, None) if project_reviewer else None
    except Exception:
        reviewer = None

    init_fn(project, org_id, month, year, reviewer)

    reviewer_name = (
        f"{reviewer.first_name} {reviewer.last_name}".strip() if reviewer else None
    )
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
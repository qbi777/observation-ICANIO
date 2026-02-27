# pulse_app/utils/initialize_devops_execution_reviews.py
"""
Called from get_devops_execution GET handler.
Reads audit items from DevOpsAuditItemMaster (pure master — no project).
Creates DevOpsReview rows for the specific project + month + year.
Never touches master data.
"""

from pulse_app.model.devops_models import Checklist, DevOpsReview
from pulse_app.model.devops_models import DevOpsAuditItemMaster
from pulse_app.model.project_review_cycle import ProjectReviewCycle
from pulse_app.model.project_reviewer import ProjectReviewer


def initialize_devops_execution_reviews(project, org_id, month, year):
    created_count = 0

    # ── Reviewer: devops_id from ProjectReviewer ──────────────────────────────
    project_reviewer = ProjectReviewer.objects.filter(
        project=project
    ).select_related("devops").first()

    reviewer      = project_reviewer.devops if project_reviewer else None
    reviewer_name = None
    reviewer_id   = None
    if reviewer:
        reviewer_name = f"{reviewer.first_name} {reviewer.last_name}".strip()
        reviewer_id   = reviewer.id

    # ── Checklists ────────────────────────────────────────────────────────────
    checklists = Checklist.objects.filter(org_id=org_id, is_deleted=False)

    for checklist in checklists:
        # Read audit items from MASTER table (no project attached)
        master_items = DevOpsAuditItemMaster.objects.filter(
            checklist=checklist,
            is_deleted=False
        ).values_list("audit_item", flat=True)

        # Audit items already created for THIS project + month + year
        existing = set(
            DevOpsReview.objects.filter(
                checklist=checklist,
                project=project,
                month=month,
                year=year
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
                    reviewer_id=reviewer_id,
                    status=None,
                    actual_score=0,
                    comment=None,
                    created_by=None,
                    updated_by=None,
                )
                created_count += 1

    # ── Ensure ProjectReviewCycle row exists ──────────────────────────────────
    cycle, created = ProjectReviewCycle.objects.get_or_create(
        project=project,
        review_type="devops",
        month=month,
        year=year,
        defaults={
            "org_id":        org_id,
            "status":        "pending",
            "reviewer_id":   reviewer_id,
            "reviewer_name": reviewer_name,
        }
    )

    if not created and not cycle.reviewer_id and reviewer_id:
        cycle.reviewer_id   = reviewer_id
        cycle.reviewer_name = reviewer_name
        cycle.save(update_fields=["reviewer_id", "reviewer_name", "updated_at"])

    return created_count
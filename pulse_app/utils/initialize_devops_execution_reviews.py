"""
pulse_app/utils/initialize_devops_execution_reviews.py

Called from get_devops_execution GET handler.
- Looks up reviewer from ProjectReviewer.devops for this project
- Creates DevOpsReview rows for the given project + month
- One set of rows per month — never overwrites existing ones
"""

from pulse_app.model.devops_models import Checklist, DevOpsReview
from pulse_app.model.project_reviewer import ProjectReviewer


def initialize_devops_execution_reviews(project, org_id, month):
    """
    Ensures a full set of DevOpsReview rows exist
    for the given project + month. Skips rows that already exist.
    Returns count of newly created rows.
    """
    created_count = 0

    # ── Get reviewer from ProjectReviewer table ───────────────────────────────
    project_reviewer = ProjectReviewer.objects.filter(
        project=project
    ).select_related("devops").first()

    reviewer = project_reviewer.devops if project_reviewer else None

    # ── Get all unique audit_items from seed project (template) ──────────────
    checklists = Checklist.objects.filter(
        org_id=org_id,
        is_deleted=False
    )

    for checklist in checklists:
        # All unique audit_items seeded across any project for this checklist
        all_audit_items = (
            DevOpsReview.objects
            .filter(checklist=checklist)
            .values_list("audit_item", flat=True)
            .distinct()
        )

        # audit_items already created for THIS project + month
        existing_for_project_month = set(
            DevOpsReview.objects
            .filter(checklist=checklist, project=project, month=month)
            .values_list("audit_item", flat=True)
        )

        for audit_item in all_audit_items:
            if audit_item not in existing_for_project_month:
                DevOpsReview.objects.create(
                    project=project,
                    checklist=checklist,
                    org_id=org_id,
                    audit_item=audit_item,
                    month=month,
                    reviewer=reviewer,
                    status=None,
                    actual_score=0,
                    comment=None,
                    created_by=None,
                    updated_by=None,
                )
                created_count += 1

    return created_count
"""
Admin endpoints: clear master data and clear review data.
"""
from django.db import ProgrammingError
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pulse_app.model.tech_execution_master_category import TechExecutionMasterCategory
from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric
from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview
from pulse_app.model.project_execution_models import (
    ProjectExecutionCategory,
    ProjectExecutionOutcome,
    ProjectExecutionSubOutcome,
    ProjectExecutionReview,
)
from pulse_app.model.devops_models import Checklist, DevOpsReview, DevOpsAuditItemMaster
from pulse_app.model.project_review_cycle import ProjectReviewCycle


def _check_confirmation(request):
    return request.META.get("HTTP_X_CONFIRM_DELETE", "").strip().lower() == "yes"


def _safe_delete(model):
    try:
        count = model.objects.all().delete()[0]
        return count, None
    except ProgrammingError:
        return 0, f"Table '{model._meta.db_table}' missing — run: python manage.py migrate"
    except Exception as e:
        return 0, str(e)


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def clear_master_data(request):
    if not _check_confirmation(request):
        return Response({"success": False, "message": "Confirmation header missing.", "hint": "Add header → X-Confirm-Delete: yes"}, status=400)
    counts, errs = {}, {}
    counts["tech_metrics"], errs["tech_metrics"] = _safe_delete(TechExecutionMasterMetric)
    counts["tech_categories"], errs["tech_categories"] = _safe_delete(TechExecutionMasterCategory)
    counts["pe_sub_outcomes"], errs["pe_sub_outcomes"] = _safe_delete(ProjectExecutionSubOutcome)
    counts["pe_outcomes"], errs["pe_outcomes"] = _safe_delete(ProjectExecutionOutcome)
    counts["pe_categories"], errs["pe_categories"] = _safe_delete(ProjectExecutionCategory)
    counts["devops_audit_masters"], errs["devops_audit_masters"] = _safe_delete(DevOpsAuditItemMaster)
    counts["devops_checklists"], errs["devops_checklists"] = _safe_delete(Checklist)
    real_errs = {k: v for k, v in errs.items() if v}
    return Response({
        "success": not real_errs,
        "message": "All master data cleared." if not real_errs else "Cleared with some errors — see 'errors'.",
        "total_deleted": sum(counts.values()),
        "breakdown": {
            "tech": {"categories": counts["tech_categories"], "metrics": counts["tech_metrics"]},
            "project_execution": {"categories": counts["pe_categories"], "outcomes": counts["pe_outcomes"], "sub_outcomes": counts["pe_sub_outcomes"]},
            "devops": {"checklists": counts["devops_checklists"], "audit_item_masters": counts["devops_audit_masters"]},
        },
        "errors": real_errs or None,
        "note": "Existing review rows (with snapshots) are unaffected.",
        "next_step": "Run POST /seed/tech-execution, /seed/project-execution, /seed/devops-execution to repopulate.",
    })


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def clear_review_data(request):
    if not _check_confirmation(request):
        return Response({"success": False, "message": "Confirmation header missing.", "hint": "Add header → X-Confirm-Delete: yes"}, status=400)
    counts, errs = {}, {}
    counts["tech_reviews"], errs["tech_reviews"] = _safe_delete(TechExecutionProjectReview)
    counts["project_reviews"], errs["project_reviews"] = _safe_delete(ProjectExecutionReview)
    counts["devops_reviews"], errs["devops_reviews"] = _safe_delete(DevOpsReview)
    counts["review_cycles"], errs["review_cycles"] = _safe_delete(ProjectReviewCycle)
    real_errs = {k: v for k, v in errs.items() if v}
    return Response({
        "success": not real_errs,
        "message": "All review data cleared." if not real_errs else "Cleared with some errors — see 'errors'.",
        "total_deleted": sum(counts.values()),
        "breakdown": {
            "tech_reviews": counts["tech_reviews"],
            "project_reviews": counts["project_reviews"],
            "devops_reviews": counts["devops_reviews"],
            "review_cycles": counts["review_cycles"],
        },
        "errors": real_errs or None,
        "note": "Master tables intact. Next review POST recreates rows with fresh snapshots from current master data.",
    })

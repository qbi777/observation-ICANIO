# pulse_app/controller/sync_master_delete.py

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
from pulse_app.model.devops_models import Checklist, DevOpsReview
from pulse_app.model.devops_models import DevOpsAuditItemMaster
from pulse_app.model.project_review_cycle import ProjectReviewCycle


def check_confirmation(request):
    return request.META.get("HTTP_X_CONFIRM_DELETE", "").strip().lower() == "yes"


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def clear_master_data(request):
    """
    DELETE /api/v1/admin/clear-master-data
    Header: X-Confirm-Delete: yes

    Clears master tables only — no review data touched.
    """
    if not check_confirmation(request):
        return Response({
            "success": False,
            "message": "Confirmation header missing.",
            "hint":    "Add header → X-Confirm-Delete: yes",
        }, status=400)

    counts = {}

    # Tech — child before parent
    counts["tech_metrics"]        = TechExecutionMasterMetric.objects.all().delete()[0]
    counts["tech_categories"]     = TechExecutionMasterCategory.objects.all().delete()[0]

    # Project — deepest child first
    counts["project_sub_outcomes"] = ProjectExecutionSubOutcome.objects.all().delete()[0]
    counts["project_outcomes"]     = ProjectExecutionOutcome.objects.all().delete()[0]
    counts["project_categories"]   = ProjectExecutionCategory.objects.all().delete()[0]

    # DevOps — audit item master first (FK child), then checklists
    counts["devops_audit_masters"] = DevOpsAuditItemMaster.objects.all().delete()[0]
    counts["devops_checklists"]    = Checklist.objects.all().delete()[0]

    return Response({
        "success":       True,
        "message":       "All master data cleared successfully.",
        "total_deleted": sum(counts.values()),
        "breakdown": {
            "tech": {
                "categories": counts["tech_categories"],
                "metrics":    counts["tech_metrics"],
            },
            "project_execution": {
                "categories":   counts["project_categories"],
                "outcomes":     counts["project_outcomes"],
                "sub_outcomes": counts["project_sub_outcomes"],
            },
            "devops": {
                "checklists":         counts["devops_checklists"],
                "audit_item_masters": counts["devops_audit_masters"],
            },
        },
        "next_step": "Run sync APIs to repopulate from CSV files.",
    })


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def clear_review_data(request):
    """
    DELETE /api/v1/admin/clear-review-data
    Header: X-Confirm-Delete: yes

    Clears all review/score rows. Master tables untouched.
    """
    if not check_confirmation(request):
        return Response({
            "success": False,
            "message": "Confirmation header missing.",
            "hint":    "Add header → X-Confirm-Delete: yes",
        }, status=400)

    counts = {}

    counts["tech_reviews"]    = TechExecutionProjectReview.objects.all().delete()[0]
    counts["project_reviews"] = ProjectExecutionReview.objects.all().delete()[0]
    counts["devops_reviews"]  = DevOpsReview.objects.all().delete()[0]
    counts["review_cycles"]   = ProjectReviewCycle.objects.all().delete()[0]

    return Response({
        "success":       True,
        "message":       "All review data cleared successfully.",
        "total_deleted": sum(counts.values()),
        "breakdown": {
            "tech_reviews":    counts["tech_reviews"],
            "project_reviews": counts["project_reviews"],
            "devops_reviews":  counts["devops_reviews"],
            "review_cycles":   counts["review_cycles"],
        },
        "note": "Master tables intact. Review rows recreated on next GET call.",
    })
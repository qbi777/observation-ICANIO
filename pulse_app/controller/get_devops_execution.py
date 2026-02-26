# pulse_app/controller/get_devops_execution.py

from datetime import datetime
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pulse_app.model.project import Project
from pulse_app.model.devops_models import Checklist, DevOpsReview
from pulse_app.model.project_reviewer import ProjectReviewer
from pulse_app.utils.initialize_devops_execution_reviews import initialize_devops_execution_reviews
from pulse_app.utils.review_cycle_validator import validate_review_period


# pulse_app/controller/get_devops_execution.py
"""
GET /org/<org_id>/projects/<project_id>/devops-execution?month=February&year=2026

Same new behavior:
  - cycle EXISTS  → review rows exist → return with scores
  - cycle MISSING → return checklist/audit_item structure, review = null
"""

from datetime import datetime

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pulse_app.model.project import Project
from pulse_app.model.devops_models import Checklist, DevOpsReview, DevOpsAuditItemMaster
from pulse_app.model.project_review_cycle import ProjectReviewCycle
from pulse_app.model.project_reviewer import ProjectReviewer
from pulse_app.utils.review_cycle_validator import validate_review_period


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_devops_execution(request, org_id, project_id):
    now   = datetime.now()
    month = request.query_params.get("month", now.strftime("%B"))
    year  = int(request.query_params.get("year", now.year))

    project = Project.objects.filter(id=project_id, is_deleted=False).first()
    if not project:
        return Response({"success": False, "message": "Project not found."}, status=404)

    invalid = validate_review_period(project, month, year)
    if invalid:
        return invalid

    # ── Cycle check ───────────────────────────────────────────────────────────
    cycle = ProjectReviewCycle.objects.filter(
        project=project, review_type="devops", month=month, year=year
    ).first()
    review_started = cycle is not None

    # ── Reviewer ──────────────────────────────────────────────────────────────
    reviewer_obj  = ProjectReviewer.objects.filter(
        project=project
    ).select_related("devops").first()
    reviewer_user = reviewer_obj.devops if reviewer_obj else None
    reviewer_data = {
        "id":   str(reviewer_user.id),
        "name": f"{reviewer_user.first_name} {reviewer_user.last_name}".strip(),
    } if reviewer_user else None

    # ── Pre-fetch reviews keyed by (checklist_id, audit_item) ─────────────────
    review_map = {}
    if review_started:
        reviews = DevOpsReview.objects.filter(
            project=project, month=month, year=year
        ).select_related("checklist")
        for r in reviews:
            review_map[(str(r.checklist_id), r.audit_item)] = r

    # ── Build response ────────────────────────────────────────────────────────
    checklists = Checklist.objects.filter(org_id=org_id, is_deleted=False)
    total_actual_score = 0.0
    data               = []

    for checklist in checklists:
        # Audit items always come from master table (not from review rows)
        audit_items_qs = DevOpsAuditItemMaster.objects.filter(
            checklist=checklist, is_deleted=False
        ).values_list("audit_item", flat=True)

        items_data = []
        for audit_item in audit_items_qs:
            review = review_map.get((str(checklist.id), audit_item))

            if review:
                total_actual_score += float(review.actual_score or 0)
                review_block = {
                    "id":           str(review.id),
                    "status":       review.status,
                    "actual_score": float(review.actual_score or 0),
                    "comment":      review.comment,
                }
            else:
                review_block = None

            items_data.append({
                "audit_item": audit_item,
                "review":     review_block,
            })

        data.append({
            "id":        str(checklist.id),
            "checklist": checklist.checklist,
            "scores":    float(checklist.scores),   # max score for this checklist
            "items":     items_data,
        })

    return Response({
        "success":          True,
        "org_id":           str(org_id),
        "project_id":       str(project_id),
        "project_name":     project.name,
        "month":            month,
        "year":             year,
        "review_started":   review_started,
        "cycle_status":     cycle.status if cycle else None,
        "reviewer":         reviewer_data,
        "total_actual_score": round(total_actual_score, 2),
        "data":             data,
    })

# pulse_app/controller/update_devops_execution_review.py
"""
DEVOPS EXECUTION REVIEW — two endpoints:

┌─────────────────────────────────────────────────────────────────────────────┐
│ POST  /org/<org_id>/users/<user_id>/projects/<project_id>/                  │
│           devops-execution-review                                            │
│                                                                             │
│  ← USE THIS ALWAYS — works for new and existing projects                   │
│  ← Body: checklist_id + audit_item + status + month + year                 │
│  ← No review_id needed                                                     │
└─────────────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────────────┐
│ PUT   /org/<org_id>/users/<user_id>/                                        │
│           devops-execution-review/<review_id>                               │
│                                                                             │
│  ← Shortcut after first POST (review_id now known)                         │
│  ← Body: status + comment only                                             │
└─────────────────────────────────────────────────────────────────────────────┘
"""

from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.model.project import Project
from pulse_app.model.devops_models import Checklist, DevOpsReview
from pulse_app.utils.trigger_review_initialization import ensure_review_initialized
from pulse_app.utils.project_response import build_project_response


STATUS_CHOICES = ["Yes", "No"]


def _serialize(review):
    return {
        "id":           str(review.id),
        "checklist_id": str(review.checklist_id),
        "checklist":    review.checklist.checklist,
        "audit_item":   review.audit_item,
        "status":       review.status,
        "actual_score": float(review.actual_score or 0),
        "comment":      review.comment,
        "month":        review.month,
        "year":         review.year,
    }


# ─────────────────────────────────────────────────────────────────────────────
# POST  (no review_id — works for new AND existing projects)
# URL:  /org/<org_id>/users/<user_id>/projects/<project_id>/devops-execution-review
# ─────────────────────────────────────────────────────────────────────────────
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_or_update_devops_execution_review(request, org_id, user_id, project_id):
    """
    Body:
    {
        "checklist":  "<checklist_uuid>",
        "audit_item": "exact audit item string",
        "status":     "Yes" | "No",
        "month":      "February",
        "year":       2026,
        "comment":    "optional"
    }

    Steps:
      1. Validate
      2. ensure_review_initialized() → new project → creates ALL rows + cycle
      3. Find the specific review row by (project + checklist + audit_item + month + year)
      4. Save status + actual_score
      5. Return row with review_id
    """
    checklist_id = request.data.get("checklist")
    audit_item   = request.data.get("audit_item", "").strip()
    status       = request.data.get("status")
    month        = request.data.get("month")
    year         = request.data.get("year")
    comment      = request.data.get("comment", "")

    if not checklist_id:
        return build_project_response("DEVOPS-REVIEW-ERROR",
            errors={"message": "checklist is required."})
    if not audit_item:
        return build_project_response("DEVOPS-REVIEW-ERROR",
            errors={"message": "audit_item is required."})
    if not status or status not in STATUS_CHOICES:
        return build_project_response("DEVOPS-REVIEW-ERROR",
            errors={"message": f"status is required and must be: {STATUS_CHOICES}"})
    if not month:
        return build_project_response("DEVOPS-REVIEW-ERROR",
            errors={"message": "month is required."})
    if not year:
        return build_project_response("DEVOPS-REVIEW-ERROR",
            errors={"message": "year is required."})

    project   = get_object_or_404(Project, id=project_id)
    checklist = get_object_or_404(Checklist, id=checklist_id, org_id=org_id, is_deleted=False)

    # ── TRIGGER (idempotent) ──────────────────────────────────────────────────
    ensure_review_initialized(project, org_id, "devops", month, int(year))

    # ── actual_score ──────────────────────────────────────────────────────────
    actual_score = float(checklist.scores) if status == "Yes" else 0.0

    # ── Find and update the review row (guaranteed to exist after trigger) ────
    review = DevOpsReview.objects.filter(
        project=project,
        checklist=checklist,
        audit_item=audit_item,
        month=month,
        year=int(year),
    ).first()

    if not review:
        # Fallback: create if somehow still missing (edge case)
        review = DevOpsReview.objects.create(
            project=project,
            checklist=checklist,
            org_id=org_id,
            audit_item=audit_item,
            month=month,
            year=int(year),
            status=status,
            actual_score=actual_score,
            comment=comment,
            updated_by=request.user,
        )
    else:
        review.status       = status
        review.actual_score = actual_score
        review.comment      = comment
        review.updated_by   = request.user
        review.save(update_fields=["status", "actual_score", "comment",
                                    "updated_by", "updated_at"])

    return build_project_response("DEVOPS-REVIEW-001", data=_serialize(review))


# ─────────────────────────────────────────────────────────────────────────────
# PUT  (review_id known — shortcut for subsequent edits)
# URL: /org/<org_id>/users/<user_id>/devops-execution-review/<review_id>
# ─────────────────────────────────────────────────────────────────────────────
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_devops_execution_review(request, org_id, user_id, review_id):
    """
    Body:
    {
        "status":  "Yes" | "No",
        "comment": "optional"
    }
    """
    review = get_object_or_404(DevOpsReview, id=review_id)

    # Safety net
    ensure_review_initialized(
        review.project, org_id, "devops", review.month, review.year
    )

    status  = request.data.get("status", review.status)
    comment = request.data.get("comment", review.comment)

    if status not in STATUS_CHOICES:
        return build_project_response("DEVOPS-REVIEW-ERROR",
            errors={"message": f"status must be one of: {STATUS_CHOICES}"})

    actual_score = float(review.checklist.scores) if status == "Yes" else 0.0

    review.status       = status
    review.actual_score = actual_score
    review.comment      = comment
    review.updated_by   = request.user
    review.save(update_fields=["status", "actual_score", "comment",
                                "updated_by", "updated_at"])

    return build_project_response("DEVOPS-REVIEW-002", data=_serialize(review))

# pulse_app/controller/devops_master_controller.py

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.model.devops_models import Checklist, DevOpsReview
from pulse_app.utils.project_response import build_project_response


# ═════════════════════════════════════════════════════════════════════════════
# CHECKLIST — CREATE
# ═════════════════════════════════════════════════════════════════════════════

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_devops_checklist(request, org_id, user_id):
    """
    POST /org/<org_id>/users/<user_id>/create-devops-checklist
    Body: { "checklist": "CI/CD", "scores": 10 }
    """
    name   = request.data.get("checklist", "").strip()
    scores = request.data.get("scores", 10)

    if not name:
        return build_project_response("DEVOPS-CHECKLIST-ERROR", errors={"message": "checklist name is required."})

    duplicate = Checklist.objects.filter(org_id=org_id, checklist=name, is_deleted=False).first()
    if duplicate:
        return build_project_response("DEVOPS-CHECKLIST-DUPLICATE", errors={
            "message":     f"Checklist '{name}' already exists.",
            "existing_id": str(duplicate.id),
        })

    try:
        with transaction.atomic():
            checklist = Checklist.objects.create(
                org_id=org_id,
                checklist=name,
                scores=scores,
                created_by=request.user,
                updated_by=request.user,
            )
        return build_project_response("DEVOPS-CHECKLIST-001", data={
            "id":        str(checklist.id),
            "checklist": checklist.checklist,
            "scores":    checklist.scores,
        })
    except Exception as e:
        return build_project_response("DEVOPS-CHECKLIST-ERROR", errors=str(e))


# ═════════════════════════════════════════════════════════════════════════════
# CHECKLIST — UPDATE
# ═════════════════════════════════════════════════════════════════════════════

@api_view(['PUT'])
@permission_classes([IsAuthenticated])
def update_devops_checklist(request, org_id, user_id, checklist_id):
    """
    PUT /org/<org_id>/users/<user_id>/devops-checklist/<checklist_id>
    Body: { "checklist": "...", "scores": 10 }
    """
    checklist = get_object_or_404(Checklist, id=checklist_id, is_deleted=False)

    checklist.checklist  = request.data.get("checklist", checklist.checklist).strip()
    checklist.scores     = request.data.get("scores", checklist.scores)
    checklist.updated_by = request.user
    checklist.save(update_fields=["checklist", "scores", "updated_by", "updated_at"])

    return build_project_response("DEVOPS-CHECKLIST-002", data={
        "id":        str(checklist.id),
        "checklist": checklist.checklist,
        "scores":    checklist.scores,
    })


# ═════════════════════════════════════════════════════════════════════════════
# CHECKLIST — DELETE (soft)
# ═════════════════════════════════════════════════════════════════════════════

@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_devops_checklist(request, org_id, user_id, checklist_id):
    """
    DELETE /org/<org_id>/users/<user_id>/devops-checklist/<checklist_id>/delete
    Soft deletes checklist. All linked DevOpsReview rows remain (for history).
    """
    checklist = get_object_or_404(Checklist, id=checklist_id, is_deleted=False)
    checklist.is_deleted = True
    checklist.updated_by = request.user
    checklist.save(update_fields=["is_deleted", "updated_by", "updated_at"])

    return build_project_response("DEVOPS-CHECKLIST-003", data={"id": str(checklist.id)})


# ═════════════════════════════════════════════════════════════════════════════
# DEVOPS REVIEW — DELETE
# DevOpsReview has no is_deleted field — hard delete is safe here
# because review rows are re-created each month by initialize_devops_execution_reviews
# ═════════════════════════════════════════════════════════════════════════════

@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_devops_review(request, org_id, user_id, review_id):
    """
    DELETE /org/<org_id>/users/<user_id>/devops-execution-review/<review_id>/delete
    """
    review = get_object_or_404(DevOpsReview, id=review_id)
    review.delete()

    return build_project_response("DEVOPS-REVIEW-003", data={"id": str(review_id)})

# pulse_app/controller/migrate_devops_audit_items.py
"""
ONE-TIME migration endpoint.

POST /api/v1/admin/migrate-devops-audit-items
Header: X-Confirm-Delete: yes

Problem: DevOpsAuditItemMaster table is empty because audit_items were previously
stored directly in DevOpsReview rows (old system). The new sync populates
DevOpsAuditItemMaster, but if sync hasn't been run yet OR old data exists,
this migration copies all distinct audit_items from DevOpsReview → DevOpsAuditItemMaster.

Run this ONCE after deploying the new code if you have existing DevOpsReview data.
After this, run POST /sync/devops-execution to keep it fresh from CSV.
"""

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pulse_app.model.devops_models import Checklist, DevOpsReview, DevOpsAuditItemMaster
from pulse_app.model.organisation import Organisation


def get_org_id():
    org = Organisation.objects.filter(is_deleted=False).first()
    return org.id if org else None


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def migrate_devops_audit_items(request):
    """
    POST /api/v1/admin/migrate-devops-audit-items
    Header: X-Confirm-Delete: yes

    Reads all distinct (checklist, audit_item) combinations from DevOpsReview
    and upserts them into DevOpsAuditItemMaster.
    Safe to run multiple times (idempotent).
    """
    if request.META.get("HTTP_X_CONFIRM_DELETE", "").strip().lower() != "yes":
        return Response({
            "success": False,
            "message": "Confirmation header missing.",
            "hint":    "Add header → X-Confirm-Delete: yes",
        }, status=400)

    org_id = get_org_id()
    if not org_id:
        return Response({"success": False, "message": "No active organisation found."}, status=500)

    # Get all distinct checklist + audit_item combinations from existing DevOpsReview rows
    existing_pairs = (
        DevOpsReview.objects
        .values("checklist_id", "audit_item")
        .distinct()
    )

    created_count = 0
    skipped_count = 0

    for pair in existing_pairs:
        checklist_id = pair["checklist_id"]
        audit_item   = pair["audit_item"]

        if not audit_item or not checklist_id:
            skipped_count += 1
            continue

        try:
            checklist = Checklist.objects.get(id=checklist_id)
        except Checklist.DoesNotExist:
            skipped_count += 1
            continue

        _, created = DevOpsAuditItemMaster.objects.get_or_create(
            checklist=checklist,
            audit_item=audit_item,
            defaults={
                "org_id":     org_id,
                "is_deleted": False,
            }
        )
        if created:
            created_count += 1
        else:
            skipped_count += 1

    # Also fix org_id on any existing rows
    DevOpsAuditItemMaster.objects.filter(org_id__isnull=True).update(org_id=org_id)

    total_master = DevOpsAuditItemMaster.objects.filter(is_deleted=False).count()

    return Response({
        "success":      True,
        "message":      "DevOps audit items migrated to DevOpsAuditItemMaster.",
        "created":      created_count,
        "already_existed": skipped_count,
        "total_in_master": total_master,
        "next_step":    "Run POST /sync/devops-execution to keep master fresh from CSV.",
    })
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

SNAPSHOT BEHAVIOUR:
  When review_started=True, audit items and scores come from existing
  DevOpsReview rows. The checklist name and max_score shown come from
  snapshot_checklist_name / snapshot_max_score — not the live Checklist FK.
  audit_item is already a TextField (always denormalized).

  When review_started=False, the template comes from DevOpsAuditItemMaster +
  live Checklist values (no rows exist yet).
"""

from datetime import datetime

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pulse_app.model.project import Project
from pulse_app.model.devops_models import Checklist, DevOpsReview
from pulse_app.model.devops_models import DevOpsAuditItemMaster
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

    # ── Is this month's review already started? ───────────────────────────────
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

    # ── Pre-fetch review rows if cycle exists ─────────────────────────────────
    # Key: (checklist_id, audit_item) → review row
    review_map = {}
    if review_started:
        reviews = DevOpsReview.objects.filter(
            project=project, month=month, year=year
        )
        for r in reviews:
            review_map[(str(r.checklist_id), r.audit_item)] = r

    # ── Build response ────────────────────────────────────────────────────────
    checklists          = Checklist.objects.filter(org_id=org_id, is_deleted=False)
    total_actual_score  = 0.0
    overall_max         = 0.0
    data                = []

    for checklist in checklists:

        if review_started:
            # ── STARTED: render from review rows (snapshot values) ────────────
            # Get all review rows for this checklist this month/year
            checklist_reviews = [
                r for r in review_map.values()
                if str(r.checklist_id) == str(checklist.id)
            ]

            # Checklist name and max_score from snapshot (first row that has one)
            first = checklist_reviews[0] if checklist_reviews else None
            checklist_name = (first.snapshot_checklist_name if first and first.snapshot_checklist_name
                              else checklist.checklist)
            max_score      = (first.snapshot_max_score if first and first.snapshot_max_score is not None
                              else float(checklist.scores or 0))

            checklist_actual = sum(float(r.actual_score or 0) for r in checklist_reviews)
            score_pct        = round((checklist_actual / max_score) * 100, 2) if max_score else 0.0

            total_actual_score += checklist_actual
            overall_max        += max_score

            items_data = []
            for r in sorted(checklist_reviews, key=lambda x: str(x.created_at)):
                items_data.append({
                    "id":           str(r.id),
                    "audit_item":   r.audit_item,          # already a text copy
                    "status":       r.status,
                    "actual_score": float(r.actual_score or 0),
                    "max_score":    max_score,
                    "comment":      r.comment,
                })

            data.append({
                "id":                 str(checklist.id),
                "checklist":          checklist_name,
                "max_score":          max_score,
                "total_actual_score": round(checklist_actual, 2),
                "score_percentage":   score_pct,
                "audit_items":        items_data,
            })

        else:
            # ── NOT STARTED: render template from master (no snapshots yet) ───
            master_items = DevOpsAuditItemMaster.objects.filter(
                checklist=checklist, is_deleted=False
            ).values_list("audit_item", flat=True)

            max_score = float(checklist.scores or 0)
            overall_max += max_score

            items_data = [
                {
                    "id":           None,
                    "audit_item":   audit_item,
                    "status":       None,
                    "actual_score": None,
                    "max_score":    max_score,
                    "comment":      None,
                }
                for audit_item in master_items
            ]

            data.append({
                "id":                 str(checklist.id),
                "checklist":          checklist.checklist,
                "max_score":          max_score,
                "total_actual_score": 0.0,
                "score_percentage":   0.0,
                "audit_items":        items_data,
            })

    return Response({
        "success":             True,
        "org_id":              str(org_id),
        "project_id":          str(project_id),
        "project_name":        project.name,
        "month":               month,
        "year":                year,
        "review_started":      review_started,
        "cycle_status":        cycle.status if cycle else None,
        "reviewer":            reviewer_data,
        "total_actual_score":  round(total_actual_score, 2),
        "overall_max_score":   overall_max,
        "overall_percentage":  round((total_actual_score / overall_max) * 100, 2) if overall_max else 0.0,
        "data":                data,
    })



# pulse_app/controller/update_devops_execution_review.py
"""
POST  /org/<org_id>/users/<user_id>/projects/<project_id>/devops-execution-review
PUT   /org/<org_id>/users/<user_id>/devops-execution-review/<review_id>

SNAPSHOT RULES:
  - audit_item is already a TextField (always denormalized since day one).
  - snapshot_checklist_name and snapshot_max_score are written ONCE by the
    trigger initializer and NEVER touched again.
  - The POST defaults block must NOT include snapshot fields.
  - The PUT update_fields list must NOT include snapshot fields.
  - Score calculation must use snapshot_max_score (not live checklist.scores)
    so old reviews recalculate correctly even if checklist score was changed.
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
        # Return snapshot values — correct even if checklist was renamed/deleted
        "checklist":    review.snapshot_checklist_name,
        "max_score":    review.snapshot_max_score,
        "audit_item":   review.audit_item,   # already a text copy
        "status":       review.status,
        "actual_score": float(review.actual_score or 0),
        "comment":      review.comment,
        "month":        review.month,
        "year":         review.year,
    }


# ─────────────────────────────────────────────────────────────────────────────
# POST — Unified. Works for new and existing projects.
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_or_update_devops_execution_review(request, org_id, user_id, project_id):
    checklist_id = request.data.get("checklist")
    audit_item   = request.data.get("audit_item", "").strip()
    status       = request.data.get("status")
    month        = request.data.get("month")
    year         = request.data.get("year")
    comment      = request.data.get("comment", "")

    if not checklist_id:
        return build_project_response("DEVOPS-REVIEW-ERROR", errors={"message": "checklist is required."})
    if not audit_item:
        return build_project_response("DEVOPS-REVIEW-ERROR", errors={"message": "audit_item is required."})
    if not status or status not in STATUS_CHOICES:
        return build_project_response("DEVOPS-REVIEW-ERROR", errors={"message": "status must be 'Yes' or 'No'."})
    if not month:
        return build_project_response("DEVOPS-REVIEW-ERROR", errors={"message": "month is required."})
    if not year:
        return build_project_response("DEVOPS-REVIEW-ERROR", errors={"message": "year is required."})

    project   = get_object_or_404(Project, id=project_id)
    checklist = get_object_or_404(Checklist, id=checklist_id, org_id=org_id, is_deleted=False)

    # Trigger: creates ALL rows with snapshots on first call, no-op on subsequent
    ensure_review_initialized(project, org_id, "devops", month, int(year))

    # Use snapshot_max_score from existing row — stays correct even if
    # checklist.scores was changed after this review period was initialized
    existing = DevOpsReview.objects.filter(
        project=project, checklist=checklist,
        audit_item=audit_item, month=month, year=int(year)
    ).first()

    max_score    = (
        existing.snapshot_max_score
        if existing and existing.snapshot_max_score is not None
        else float(checklist.scores or 0)
    )
    actual_score = max_score if status == "Yes" else 0.0

    # ── defaults NEVER include snapshot fields ────────────────────────────────
    review, _ = DevOpsReview.objects.update_or_create(
        project=project,
        checklist=checklist,
        audit_item=audit_item,
        month=month,
        year=int(year),
        defaults={
            "org_id":       org_id,
            "status":       status,
            "actual_score": actual_score,
            "comment":      comment,
            "updated_by":   request.user,
        }
    )

    return build_project_response("DEVOPS-REVIEW-001", data=_serialize(review))


# ─────────────────────────────────────────────────────────────────────────────
# PUT — Update by review_id. update_fields NEVER includes snapshot columns.
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_devops_execution_review(request, org_id, user_id, review_id):
    review  = get_object_or_404(DevOpsReview, id=review_id)
    status  = request.data.get("status", review.status)
    comment = request.data.get("comment", review.comment)

    if status not in STATUS_CHOICES:
        return build_project_response("DEVOPS-REVIEW-ERROR", errors={"message": "status must be 'Yes' or 'No'."})

    # Use snapshot_max_score — never live checklist.scores
    max_score    = review.snapshot_max_score if review.snapshot_max_score is not None \
                   else float(review.checklist.scores or 0)
    actual_score = max_score if status == "Yes" else 0.0

    review.status       = status
    review.actual_score = actual_score
    review.comment      = comment
    review.updated_by   = request.user
    # snapshot_* fields are intentionally NOT in update_fields
    review.save(update_fields=[
        "status", "actual_score", "comment", "updated_by", "updated_at"
    ])

    return build_project_response("DEVOPS-REVIEW-002", data=_serialize(review))

# ─────────────────────────────────────────────────────────────────────────────
# PUT — Update by review_id. update_fields NEVER includes snapshot columns.
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_devops_execution_review(request, org_id, user_id, review_id):
    review  = get_object_or_404(DevOpsReview, id=review_id)
    status  = request.data.get("status", review.status)
    comment = request.data.get("comment", review.comment)

    if status not in STATUS_CHOICES:
        return build_project_response("DEVOPS-REVIEW-ERROR", errors={"message": "status must be 'Yes' or 'No'."})

    # Use snapshot_max_score — never live checklist.scores
    max_score    = review.snapshot_max_score if review.snapshot_max_score is not None \
                   else float(review.checklist.scores or 0)
    actual_score = max_score if status == "Yes" else 0.0

    review.status       = status
    review.actual_score = actual_score
    review.comment      = comment
    review.updated_by   = request.user
    # snapshot_* fields are intentionally NOT in update_fields
    review.save(update_fields=[
        "status", "actual_score", "comment", "updated_by", "updated_at"
    ])

    return build_project_response("DEVOPS-REVIEW-002", data=_serialize(review))


# pulse_app/controller/devops_master_controller.py
"""
CRUD for DevOps master tables:
  - Checklist (master)
  - DevOpsAuditItemMaster (master)
  - DevOpsReview (hard delete only — no is_deleted field)

SNAPSHOT AWARENESS:
  DevOpsReview already stores audit_item as a TextField (fully denormalized).
  snapshot_checklist_name and snapshot_max_score are added for the same reason.
  When a checklist is updated/deleted, existing review rows are unaffected.
"""

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.model.devops_models import Checklist, DevOpsReview
from pulse_app.model.devops_models import DevOpsAuditItemMaster
from pulse_app.utils.project_response import build_project_response


# ═════════════════════════════════════════════════════════════════════════════
# CHECKLIST — CREATE
# ═════════════════════════════════════════════════════════════════════════════

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_devops_checklist(request, org_id, user_id):
    """
    POST /org/<org_id>/users/<user_id>/create-devops-checklist
    Body: { "checklist": "CI/CD Pipeline", "scores": 10 }
    """
    name   = request.data.get("checklist", "").strip()
    scores = request.data.get("scores", 10)

    if not name:
        return build_project_response("DEVOPS-CHECKLIST-ERROR",
            errors={"message": "checklist name is required."})

    dup = Checklist.objects.filter(org_id=org_id, checklist=name, is_deleted=False).first()
    if dup:
        return build_project_response("DEVOPS-CHECKLIST-DUPLICATE", errors={
            "message": f"Checklist '{name}' already exists.",
            "existing_id": str(dup.id),
        })

    try:
        with transaction.atomic():
            checklist = Checklist.objects.create(
                org_id=org_id, checklist=name, scores=scores,
                created_by=request.user, updated_by=request.user,
            )
        return build_project_response("DEVOPS-CHECKLIST-001", data={
            "id": str(checklist.id),
            "checklist": checklist.checklist,
            "scores": checklist.scores,
        })
    except Exception as e:
        return build_project_response("DEVOPS-CHECKLIST-ERROR", errors=str(e))


# ═════════════════════════════════════════════════════════════════════════════
# CHECKLIST — UPDATE
# Snapshot note: existing review rows keep their snapshot_checklist_name and
# snapshot_max_score. Only future reviews see the updated name/score.
# ═════════════════════════════════════════════════════════════════════════════

@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_devops_checklist(request, org_id, user_id, checklist_id):
    """
    PUT /org/<org_id>/users/<user_id>/devops-checklist/<checklist_id>
    Body: { "checklist": "...", "scores": 10 }
    """
    checklist  = get_object_or_404(Checklist, id=checklist_id, is_deleted=False)
    old_name   = checklist.checklist
    old_scores = checklist.scores

    checklist.checklist  = request.data.get("checklist", checklist.checklist).strip()
    checklist.scores     = request.data.get("scores", checklist.scores)
    checklist.updated_by = request.user
    checklist.save(update_fields=["checklist", "scores", "updated_by", "updated_at"])

    affected = DevOpsReview.objects.filter(snapshot_checklist_name=old_name).count()

    return build_project_response("DEVOPS-CHECKLIST-002", data={
        "id": str(checklist.id),
        "checklist": checklist.checklist,
        "scores": checklist.scores,
        "snapshot_note": (
            f"{affected} existing review row(s) still reference '{old_name}' "
            f"(max_score={old_scores}) in their snapshots — this is correct by design."
        ) if affected > 0 else None,
    })


# ═════════════════════════════════════════════════════════════════════════════
# CHECKLIST — DELETE (soft)
# Also soft-deletes linked DevOpsAuditItemMaster rows (template items).
# Existing DevOpsReview rows (with snapshots) are intentionally unaffected.
# ═════════════════════════════════════════════════════════════════════════════

@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_devops_checklist(request, org_id, user_id, checklist_id):
    """
    DELETE /org/<org_id>/users/<user_id>/devops-checklist/<checklist_id>/delete
    """
    checklist = get_object_or_404(Checklist, id=checklist_id, is_deleted=False)

    with transaction.atomic():
        # Soft delete master audit items (template) — these are the future-facing rows
        master_deleted = DevOpsAuditItemMaster.objects.filter(
            checklist=checklist, is_deleted=False
        ).update(is_deleted=True)

        checklist.is_deleted = True
        checklist.updated_by = request.user
        checklist.save(update_fields=["is_deleted", "updated_by", "updated_at"])

    # DevOpsReview rows (actual project reviews) are NOT touched —
    # they have snapshot_checklist_name so they're self-contained
    review_count = DevOpsReview.objects.filter(checklist=checklist).count()

    return build_project_response("DEVOPS-CHECKLIST-003", data={
        "id": str(checklist.id),
        "audit_item_masters_deleted": master_deleted,
        "existing_review_rows_preserved": review_count,
        "snapshot_note": (
            "Existing review rows are unaffected — they carry snapshot_checklist_name "
            "and snapshot_max_score so they remain readable even after checklist deletion."
        ),
    })


# ═════════════════════════════════════════════════════════════════════════════
# DEVOPS REVIEW — HARD DELETE
# No is_deleted field on DevOpsReview — hard delete is the only option.
# ═════════════════════════════════════════════════════════════════════════════

@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_devops_review(request, org_id, user_id, review_id):
    """
    DELETE /org/<org_id>/users/<user_id>/devops-execution-review/<review_id>/delete
    Hard delete — DevOpsReview has no is_deleted field.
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
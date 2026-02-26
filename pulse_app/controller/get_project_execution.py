# pulse_app/controller/get_project_execution.py

from datetime import datetime
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pulse_app.model.project import Project
from pulse_app.model.project_execution_models import (
    ProjectExecutionCategory,
    ProjectExecutionOutcome,
    ProjectExecutionSubOutcome,
    ProjectExecutionReview,
)
from pulse_app.model.project_reviewer import ProjectReviewer
from pulse_app.utils.initialize_project_execution_reviews import initialize_project_execution_reviews
from pulse_app.utils.review_cycle_validator import validate_review_period


# pulse_app/controller/get_project_execution.py
"""
GET /org/<org_id>/projects/<project_id>/project-execution?month=February&year=2026

Same new behavior:
  - cycle EXISTS  → review rows exist → return with scores
  - cycle MISSING → return master/outcome structure, review = null everywhere
"""

from datetime import datetime

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pulse_app.model.project import Project
from pulse_app.model.project_execution_models import (
    ProjectExecutionCategory,
    ProjectExecutionOutcome,
    ProjectExecutionSubOutcome,
    ProjectExecutionReview,
)
from pulse_app.model.project_review_cycle import ProjectReviewCycle
from pulse_app.model.project_reviewer import ProjectReviewer
from pulse_app.utils.review_cycle_validator import validate_review_period


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_execution(request, org_id, project_id):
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
        project=project, review_type="project", month=month, year=year
    ).first()
    review_started = cycle is not None

    # ── Reviewer ──────────────────────────────────────────────────────────────
    reviewer_obj  = ProjectReviewer.objects.filter(
        project=project
    ).select_related("project_execution").first()
    reviewer_user = reviewer_obj.project_execution if reviewer_obj else None
    reviewer_data = {
        "id":   str(reviewer_user.id),
        "name": f"{reviewer_user.first_name} {reviewer_user.last_name}".strip(),
    } if reviewer_user else None

    # ── Pre-fetch reviews (only if cycle exists) ──────────────────────────────
    review_map = {}
    if review_started:
        reviews = ProjectExecutionReview.objects.filter(
            project=project, month=month, year=year
        )
        for r in reviews:
            # Key: outcome_id + sub_outcome_id (None if no sub)
            key = f"{r.outcome_id}::{r.sub_outcome_id}"
            review_map[key] = r

    # ── Build response tree ───────────────────────────────────────────────────
    categories = ProjectExecutionCategory.objects.filter(
        org_id=org_id, is_deleted=False
    )

    total_weighted_score = 0.0
    data                 = []

    for category in categories:
        outcomes_data = []
        outcomes = ProjectExecutionOutcome.objects.filter(
            category=category, is_deleted=False
        )

        for outcome in outcomes:
            sub_outcomes = ProjectExecutionSubOutcome.objects.filter(
                outcome=outcome, is_deleted=False
            )

            def _review_block(review):
                if not review:
                    return None
                if review.weighted_score:
                    total_weighted_score_ref = float(review.weighted_score)
                return {
                    "id":             str(review.id),
                    "status":         review.status,
                    "score":          float(review.score),
                    "weighted_score": float(review.weighted_score),
                    "comments":       review.comments,
                }

            if sub_outcomes.exists():
                subs_data = []
                for sub in sub_outcomes:
                    key    = f"{outcome.id}::{sub.id}"
                    review = review_map.get(key)
                    if review and review.weighted_score:
                        total_weighted_score += float(review.weighted_score)
                    subs_data.append({
                        "id":               str(sub.id),
                        "name":             sub.name,
                        "weight_percentage": float(sub.weight_percentage),
                        "review":           _review_block(review),
                    })

                outcomes_data.append({
                    "id":               str(outcome.id),
                    "name":             outcome.name,
                    "weight_percentage": float(outcome.weight_percentage),
                    "sub_outcomes":     subs_data,
                    "review":           None,  # sub-outcomes carry the review
                })
            else:
                key    = f"{outcome.id}::None"
                review = review_map.get(key)
                if review and review.weighted_score:
                    total_weighted_score += float(review.weighted_score)
                outcomes_data.append({
                    "id":               str(outcome.id),
                    "name":             outcome.name,
                    "weight_percentage": float(outcome.weight_percentage),
                    "sub_outcomes":     [],
                    "review":           _review_block(review),
                })

        data.append({
            "id":               str(category.id),
            "name":             category.name,
            "weight_percentage": float(category.weight_percentage),
            "outcomes":         outcomes_data,
        })

    return Response({
        "success":            True,
        "org_id":             str(org_id),
        "project_id":         str(project_id),
        "project_name":       project.name,
        "month":              month,
        "year":               year,
        "review_started":     review_started,
        "cycle_status":       cycle.status if cycle else None,
        "reviewer":           reviewer_data,
        "total_weighted_score": round(total_weighted_score, 2),
        "data":               data,
    })



# pulse_app/controller/update_project_execution_review.py
"""
POST  /org/<org_id>/users/<user_id>/projects/<project_id>/project-execution-review
PUT   /org/<org_id>/users/<user_id>/project-execution-review/<review_id>

SNAPSHOT RULES:
  - Snapshot fields (snapshot_category_name, snapshot_outcome_name,
    snapshot_sub_outcome_name, snapshot_weight_percentage) are written ONCE
    by the trigger initializer and NEVER touched again.
  - The POST defaults block must NOT include snapshot fields.
  - The PUT update_fields list must NOT include snapshot fields.
  - Score calculation must use snapshot_weight_percentage (not live master)
    so old reviews recalculate correctly even if master was changed.
"""

from decimal import Decimal, ROUND_HALF_UP

from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.model.project import Project
from pulse_app.model.project_execution_models import (
    ProjectExecutionOutcome,
    ProjectExecutionSubOutcome,
    ProjectExecutionReview,
)
from pulse_app.utils.trigger_review_initialization import ensure_review_initialized
from pulse_app.utils.project_response import build_project_response


STATUS_CHOICES = ["yes", "no"]


def _calc_scores(status, weight_percentage):
    wp = Decimal(str(weight_percentage))
    if status == "yes":
        score          = wp
        weighted_score = ((wp / Decimal("5")) * (wp / Decimal("100"))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    else:
        score          = Decimal("0")
        weighted_score = Decimal("0")
    return score, weighted_score


def _serialize(review):
    return {
        "id":             str(review.id),
        # Return snapshot values — correct even if master was renamed/deleted
        "category":       review.snapshot_category_name,
        "outcome":        review.snapshot_outcome_name,
        "sub_outcome":    review.snapshot_sub_outcome_name,
        "weight_percentage": float(review.snapshot_weight_percentage) if review.snapshot_weight_percentage else None,
        "outcome_id":     str(review.outcome_id),
        "sub_outcome_id": str(review.sub_outcome_id) if review.sub_outcome_id else None,
        "status":         review.status,
        "score":          float(review.score),
        "weighted_score": float(review.weighted_score),
        "comments":       review.comments,
        "month":          review.month,
        "year":           review.year,
    }


# ─────────────────────────────────────────────────────────────────────────────
# POST — Unified. Works for new and existing projects.
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_or_update_project_execution_review(request, org_id, user_id, project_id):
    outcome_id     = request.data.get("outcome")
    sub_outcome_id = request.data.get("sub_outcome")
    status         = request.data.get("status")
    month          = request.data.get("month")
    year           = request.data.get("year")
    comments       = request.data.get("comments", "")

    if not outcome_id:
        return build_project_response("PE-REVIEW-ERROR", errors={"message": "outcome is required."})
    if not status or status not in STATUS_CHOICES:
        return build_project_response("PE-REVIEW-ERROR", errors={"message": "status must be 'yes' or 'no'."})
    if not month:
        return build_project_response("PE-REVIEW-ERROR", errors={"message": "month is required."})
    if not year:
        return build_project_response("PE-REVIEW-ERROR", errors={"message": "year is required."})

    project     = get_object_or_404(Project, id=project_id)
    outcome     = get_object_or_404(ProjectExecutionOutcome, id=outcome_id, is_deleted=False)
    sub_outcome = None
    if sub_outcome_id:
        sub_outcome = get_object_or_404(ProjectExecutionSubOutcome, id=sub_outcome_id, is_deleted=False)

    # Trigger: creates ALL rows with snapshots on first call, no-op on subsequent
    ensure_review_initialized(project, org_id, "project", month, int(year))

    # Use snapshot_weight_percentage from existing row for score calculation
    # so it stays consistent even if master weight was changed after creation
    existing = ProjectExecutionReview.objects.filter(
        project=project, outcome=outcome,
        sub_outcome=sub_outcome, month=month, year=int(year)
    ).first()

    weight_percentage = (
        existing.snapshot_weight_percentage
        if existing and existing.snapshot_weight_percentage is not None
        else (sub_outcome or outcome).weight_percentage
    )

    score, w_score = _calc_scores(status, weight_percentage)

    # ── defaults NEVER include snapshot fields ────────────────────────────────
    review, _ = ProjectExecutionReview.objects.update_or_create(
        project=project,
        outcome=outcome,
        sub_outcome=sub_outcome,
        month=month,
        year=int(year),
        defaults={
            "org_id":         org_id,
            "category":       outcome.category,
            "status":         status,
            "score":          score,
            "weighted_score": w_score,
            "comments":       comments,
            "reviewer":       request.user,
        }
    )

    return build_project_response("PE-REVIEW-001", data=_serialize(review))


# ─────────────────────────────────────────────────────────────────────────────
# PUT — Update by review_id. update_fields NEVER includes snapshot columns.
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project_execution_review(request, org_id, user_id, review_id):
    review   = get_object_or_404(ProjectExecutionReview, id=review_id)
    status   = request.data.get("status", review.status)
    comments = request.data.get("comments", review.comments)

    if status not in STATUS_CHOICES:
        return build_project_response("PE-REVIEW-ERROR", errors={"message": "status must be 'yes' or 'no'."})

    # Use snapshot_weight_percentage — never live master value
    weight_percentage = (
        review.snapshot_weight_percentage
        if review.snapshot_weight_percentage is not None
        else (review.sub_outcome or review.outcome).weight_percentage
    )

    score, w_score = _calc_scores(status, weight_percentage)

    review.status         = status
    review.score          = score
    review.weighted_score = w_score
    review.comments       = comments
    review.reviewer       = request.user
    # snapshot_* fields are intentionally NOT in update_fields
    review.save(update_fields=[
        "status", "score", "weighted_score", "comments", "reviewer", "updated_at"
    ])

    return build_project_response("PE-REVIEW-002", data=_serialize(review))

# pulse_app/controller/project_execution_master_controller.py
"""
CRUD for Project Execution master tables:
  - ProjectExecutionCategory
  - ProjectExecutionOutcome
  - ProjectExecutionSubOutcome

SNAPSHOT AWARENESS:
  When any master item is updated/deleted, existing review rows keep their
  snapshot_* fields exactly as they were at creation time. This is correct.
  Only reviews created in future months will see the updated master data.
"""

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.model.project_execution_models import (
    ProjectExecutionCategory,
    ProjectExecutionOutcome,
    ProjectExecutionSubOutcome,
    ProjectExecutionReview,
)
from pulse_app.utils.project_response import build_project_response


# ═════════════════════════════════════════════════════════════════════════════
# CATEGORY
# ═════════════════════════════════════════════════════════════════════════════

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_project_execution_category(request, org_id, user_id):
    name              = request.data.get("name", "").strip()
    weight_percentage = request.data.get("weight_percentage")

    if not name:
        return build_project_response("PE-CATEGORY-ERROR",
            errors={"message": "name is required."})
    if weight_percentage is None:
        return build_project_response("PE-CATEGORY-ERROR",
            errors={"message": "weight_percentage is required."})

    duplicate = ProjectExecutionCategory.objects.filter(
        org_id=org_id, name=name, is_deleted=False
    ).first()
    if duplicate:
        return build_project_response("PE-CATEGORY-DUPLICATE", errors={
            "message": f"Category '{name}' already exists.",
            "existing_id": str(duplicate.id),
        })

    try:
        with transaction.atomic():
            category = ProjectExecutionCategory.objects.create(
                org_id=org_id, name=name,
                weight_percentage=weight_percentage,
                created_by=request.user, updated_by=request.user,
            )
        return build_project_response("PE-CATEGORY-001", data={
            "id": str(category.id), "name": category.name,
            "weight_percentage": float(category.weight_percentage),
        })
    except Exception as e:
        return build_project_response("PE-CATEGORY-ERROR", errors=str(e))


@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project_execution_category(request, org_id, user_id, category_id):
    category = get_object_or_404(ProjectExecutionCategory, id=category_id, is_deleted=False)
    old_name = category.name

    name              = request.data.get("name", category.name).strip()
    weight_percentage = request.data.get("weight_percentage", category.weight_percentage)

    if name != old_name:
        dup = ProjectExecutionCategory.objects.filter(
            org_id=org_id, name=name, is_deleted=False
        ).exclude(id=category_id).first()
        if dup:
            return build_project_response("PE-CATEGORY-DUPLICATE", errors={
                "message": f"Category '{name}' already exists.",
                "existing_id": str(dup.id),
            })

    category.name              = name
    category.weight_percentage = weight_percentage
    category.updated_by        = request.user
    category.save(update_fields=["name", "weight_percentage", "updated_by", "updated_at"])

    affected = ProjectExecutionReview.objects.filter(snapshot_category_name=old_name).count()

    return build_project_response("PE-CATEGORY-002", data={
        "id": str(category.id), "name": category.name,
        "weight_percentage": float(category.weight_percentage),
        "snapshot_note": (
            f"{affected} existing review row(s) still reference '{old_name}' "
            f"in their snapshots — this is correct by design."
        ) if affected > 0 else None,
    })


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_project_execution_category(request, org_id, user_id, category_id):
    category = get_object_or_404(ProjectExecutionCategory, id=category_id, is_deleted=False)

    with transaction.atomic():
        # Soft delete sub-outcomes → outcomes → category (deepest first)
        outcome_ids = list(ProjectExecutionOutcome.objects.filter(
            category=category, is_deleted=False
        ).values_list("id", flat=True))

        sub_deleted = ProjectExecutionSubOutcome.objects.filter(
            outcome_id__in=outcome_ids, is_deleted=False
        ).update(is_deleted=True)

        outcomes_deleted = ProjectExecutionOutcome.objects.filter(
            category=category, is_deleted=False
        ).update(is_deleted=True)

        category.is_deleted = True
        category.updated_by = request.user
        category.save(update_fields=["is_deleted", "updated_by", "updated_at"])

    return build_project_response("PE-CATEGORY-003", data={
        "id": str(category.id),
        "outcomes_deleted":     outcomes_deleted,
        "sub_outcomes_deleted": sub_deleted,
        "snapshot_note": "Existing review rows retain their snapshots and are unaffected.",
    })


# ═════════════════════════════════════════════════════════════════════════════
# OUTCOME
# ═════════════════════════════════════════════════════════════════════════════

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_project_execution_outcome(request, org_id, user_id):
    category_id       = request.data.get("category")
    name              = request.data.get("name", "").strip()
    weight_percentage = request.data.get("weight_percentage")

    if not category_id:
        return build_project_response("PE-OUTCOME-ERROR",
            errors={"message": "category is required."})
    if not name:
        return build_project_response("PE-OUTCOME-ERROR",
            errors={"message": "name is required."})
    if weight_percentage is None:
        return build_project_response("PE-OUTCOME-ERROR",
            errors={"message": "weight_percentage is required."})

    category = get_object_or_404(ProjectExecutionCategory, id=category_id, is_deleted=False)

    dup = ProjectExecutionOutcome.objects.filter(
        category=category, name=name, is_deleted=False
    ).first()
    if dup:
        return build_project_response("PE-OUTCOME-DUPLICATE", errors={
            "message": f"Outcome '{name}' already exists under this category.",
            "existing_id": str(dup.id),
        })

    try:
        with transaction.atomic():
            outcome = ProjectExecutionOutcome.objects.create(
                org_id=org_id, category=category, name=name,
                weight_percentage=weight_percentage,
                created_by=request.user, updated_by=request.user,
            )
        return build_project_response("PE-OUTCOME-001", data={
            "id": str(outcome.id), "category_id": str(category.id),
            "name": outcome.name,
            "weight_percentage": float(outcome.weight_percentage),
        })
    except Exception as e:
        return build_project_response("PE-OUTCOME-ERROR", errors=str(e))


@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project_execution_outcome(request, org_id, user_id, outcome_id):
    outcome  = get_object_or_404(ProjectExecutionOutcome, id=outcome_id, is_deleted=False)
    old_name = outcome.name
    old_weight = outcome.weight_percentage

    outcome.name              = request.data.get("name", outcome.name).strip()
    outcome.weight_percentage = request.data.get("weight_percentage", outcome.weight_percentage)
    outcome.updated_by        = request.user
    outcome.save(update_fields=["name", "weight_percentage", "updated_by", "updated_at"])

    affected = ProjectExecutionReview.objects.filter(snapshot_outcome_name=old_name).count()

    return build_project_response("PE-OUTCOME-002", data={
        "id": str(outcome.id), "category_id": str(outcome.category.id),
        "name": outcome.name,
        "weight_percentage": float(outcome.weight_percentage),
        "snapshot_note": (
            f"{affected} existing review row(s) still reference '{old_name}' "
            f"(weight={old_weight}) in their snapshots — this is correct by design."
        ) if affected > 0 else None,
    })


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_project_execution_outcome(request, org_id, user_id, outcome_id):
    outcome = get_object_or_404(ProjectExecutionOutcome, id=outcome_id, is_deleted=False)

    with transaction.atomic():
        sub_deleted = ProjectExecutionSubOutcome.objects.filter(
            outcome=outcome, is_deleted=False
        ).update(is_deleted=True)

        outcome.is_deleted = True
        outcome.updated_by = request.user
        outcome.save(update_fields=["is_deleted", "updated_by", "updated_at"])

    return build_project_response("PE-OUTCOME-003", data={
        "id": str(outcome.id),
        "sub_outcomes_deleted": sub_deleted,
        "snapshot_note": "Existing review rows retain their snapshots and are unaffected.",
    })


# ═════════════════════════════════════════════════════════════════════════════
# SUB-OUTCOME
# ═════════════════════════════════════════════════════════════════════════════

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_project_execution_sub_outcome(request, org_id, user_id):
    outcome_id        = request.data.get("outcome")
    name              = request.data.get("name", "").strip()
    weight_percentage = request.data.get("weight_percentage")

    if not outcome_id:
        return build_project_response("PE-SUB-OUTCOME-ERROR",
            errors={"message": "outcome is required."})
    if not name:
        return build_project_response("PE-SUB-OUTCOME-ERROR",
            errors={"message": "name is required."})
    if weight_percentage is None:
        return build_project_response("PE-SUB-OUTCOME-ERROR",
            errors={"message": "weight_percentage is required."})

    outcome = get_object_or_404(ProjectExecutionOutcome, id=outcome_id, is_deleted=False)

    dup = ProjectExecutionSubOutcome.objects.filter(
        outcome=outcome, name=name, is_deleted=False
    ).first()
    if dup:
        return build_project_response("PE-SUB-OUTCOME-DUPLICATE", errors={
            "message": f"Sub-outcome '{name}' already exists under this outcome.",
            "existing_id": str(dup.id),
        })

    try:
        with transaction.atomic():
            sub = ProjectExecutionSubOutcome.objects.create(
                org_id=org_id, outcome=outcome, name=name,
                weight_percentage=weight_percentage,
                created_by=request.user, updated_by=request.user,
            )
        return build_project_response("PE-SUB-OUTCOME-001", data={
            "id": str(sub.id), "outcome_id": str(outcome.id),
            "name": sub.name,
            "weight_percentage": float(sub.weight_percentage),
        })
    except Exception as e:
        return build_project_response("PE-SUB-OUTCOME-ERROR", errors=str(e))


@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project_execution_sub_outcome(request, org_id, user_id, sub_outcome_id):
    sub      = get_object_or_404(ProjectExecutionSubOutcome, id=sub_outcome_id, is_deleted=False)
    old_name = sub.name
    old_weight = sub.weight_percentage

    sub.name              = request.data.get("name", sub.name).strip()
    sub.weight_percentage = request.data.get("weight_percentage", sub.weight_percentage)
    sub.updated_by        = request.user
    sub.save(update_fields=["name", "weight_percentage", "updated_by", "updated_at"])

    affected = ProjectExecutionReview.objects.filter(snapshot_sub_outcome_name=old_name).count()

    return build_project_response("PE-SUB-OUTCOME-002", data={
        "id": str(sub.id), "outcome_id": str(sub.outcome.id),
        "name": sub.name,
        "weight_percentage": float(sub.weight_percentage),
        "snapshot_note": (
            f"{affected} existing review row(s) still reference '{old_name}' "
            f"(weight={old_weight}) in their snapshots — this is correct by design."
        ) if affected > 0 else None,
    })


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_project_execution_sub_outcome(request, org_id, user_id, sub_outcome_id):
    sub = get_object_or_404(ProjectExecutionSubOutcome, id=sub_outcome_id, is_deleted=False)
    sub.is_deleted = True
    sub.updated_by = request.user
    sub.save(update_fields=["is_deleted", "updated_by", "updated_at"])

    return build_project_response("PE-SUB-OUTCOME-003", data={
        "id": str(sub.id),
        "snapshot_note": "Existing review rows retain their snapshots and are unaffected.",
    })
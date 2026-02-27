# pulse_app/controller/tech_execution_project_review_controller.py
"""
POST  /org/<org_id>/users/<user_id>/projects/<project_id>/tech-execution-review
PUT   /org/<org_id>/users/<user_id>/tech-execution-project-review/<review_id>

SNAPSHOT RULES:
  - Snapshot fields (snapshot_category_name, snapshot_sub_category,
    snapshot_metric_percentage, snapshot_scoring_criteria) are written ONCE
    by the trigger initializer (_init_tech_reviews) and NEVER touched again.
  - The POST update_or_create defaults block must NOT include snapshot fields.
  - The PUT update_fields list must NOT include snapshot fields.
  - Score calculation must use snapshot_scoring_criteria (not live master value)
    so old reviews recalculate correctly even if master was changed.
"""

from decimal import Decimal, ROUND_HALF_UP

from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.model.project import Project
from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric
from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview
from pulse_app.model.tech_weightage import TechWeightage
from pulse_app.utils.trigger_review_initialization import ensure_review_initialized
from pulse_app.utils.project_response import build_project_response


def _calc_score(weightage_value, scoring_criteria, metric_percentage):
    if not scoring_criteria or scoring_criteria == 0:
        return Decimal("0.00")
    result = (Decimal(str(weightage_value)) / Decimal(str(scoring_criteria))) \
             * Decimal(str(metric_percentage))
    return result.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _serialize(review):
    return {
        "id":               str(review.id),
        "project_id":       str(review.project_id),
        "master_metric_id": str(review.master_metric_id),
        # Always return snapshot values — these are what was true when review was created
        "category":         review.snapshot_category_name,
        "metric":           review.snapshot_sub_category,
        "metric_percentage":float(review.snapshot_metric_percentage) if review.snapshot_metric_percentage else None,
        "scoring_criteria": review.snapshot_scoring_criteria,
        "month":            review.month,
        "year":             review.year,
        "weightage": {
            "id":    str(review.weightage.id),
            "value": review.weightage.value,
            "label": review.weightage.label,
        } if review.weightage else None,
        "score":            float(review.score),
        "score_percentage": float(review.score_percentage),
        "comments":         review.comments,
    }


# ─────────────────────────────────────────────────────────────────────────────
# POST — Unified. Works for new and existing projects. UI always calls this.
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_or_update_tech_execution_review(request, org_id, user_id, project_id):
    master_metric_id = request.data.get("master_metric")
    weightage_id     = request.data.get("weightage")
    month            = request.data.get("month")
    year             = request.data.get("year")
    comments         = request.data.get("comments", "")

    if not all([master_metric_id, weightage_id, month, year]):
        return build_project_response("TECH-REVIEW-ERROR",
            errors={"message": "master_metric, weightage, month and year are required."})

    project       = get_object_or_404(Project, id=project_id)
    master_metric = get_object_or_404(TechExecutionMasterMetric, id=master_metric_id, is_deleted=False)
    weightage     = get_object_or_404(TechWeightage, id=weightage_id, org_id=org_id, is_deleted=False)

    # Trigger: creates ALL rows with snapshots on first call, no-op on subsequent
    ensure_review_initialized(project, org_id, "tech", month, int(year))

    # Recalculate using snapshot_scoring_criteria from the already-created row
    # so the score stays consistent with what was configured at review creation time
    existing = TechExecutionProjectReview.objects.filter(
        project=project, master_metric=master_metric, month=month, year=int(year)
    ).first()

    scoring_criteria  = (
        existing.snapshot_scoring_criteria
        if existing and existing.snapshot_scoring_criteria
        else master_metric.scoring_criteria or 5
    )
    metric_percentage = (
        existing.snapshot_metric_percentage
        if existing and existing.snapshot_metric_percentage
        else master_metric.metric_percentage or Decimal("0")
    )

    score_pct = _calc_score(weightage.value, scoring_criteria, metric_percentage)

    # ── update_or_create: defaults NEVER include snapshot fields ─────────────
    review, created = TechExecutionProjectReview.objects.update_or_create(
        project=project,
        master_metric=master_metric,
        month=month,
        year=int(year),
        defaults={
            # Live fields only — snapshots written by trigger, never overwritten
            "weightage":        weightage,
            "score":            weightage.value,
            "score_percentage": score_pct,
            "comments":         comments,
            "reviewer":         request.user,
            "updated_by":       request.user,
        }
    )

    return build_project_response("TECH-REVIEW-001", data=_serialize(review))


# ─────────────────────────────────────────────────────────────────────────────
# PUT — Update by review_id. update_fields NEVER includes snapshot columns.
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_tech_execution_project_review(request, org_id, user_id, review_id):
    review    = get_object_or_404(TechExecutionProjectReview, id=review_id, is_deleted=False)
    comments  = request.data.get("comments", review.comments)

    update_fields = ["comments", "reviewer", "updated_by", "updated_at"]

    weightage_id = request.data.get("weightage")
    if weightage_id:
        weightage = get_object_or_404(TechWeightage, id=weightage_id, org_id=org_id, is_deleted=False)

        # Use snapshot values for recalculation — never live master values
        scoring_criteria  = review.snapshot_scoring_criteria  or 5
        metric_percentage = review.snapshot_metric_percentage or Decimal("0")

        score_pct = _calc_score(weightage.value, scoring_criteria, metric_percentage)

        review.weightage        = weightage
        review.score            = weightage.value
        review.score_percentage = score_pct
        update_fields += ["weightage", "score", "score_percentage"]

    review.comments   = comments
    review.reviewer   = request.user
    review.updated_by = request.user
    # snapshot_* fields are intentionally NOT in update_fields
    review.save(update_fields=list(set(update_fields)))

    return build_project_response("TECH-REVIEW-002", data=_serialize(review))
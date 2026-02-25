# pulse_app/controller/tech_execution_project_review_controller.py
"""
TECH EXECUTION REVIEW — two endpoints:

┌─────────────────────────────────────────────────────────────────────────────┐
│ POST  /org/<org_id>/users/<user_id>/projects/<project_id>/                  │
│           tech-execution-review                                              │
│                                                                             │
│  ← USE THIS ALWAYS — works for both new and existing projects               │
│  ← Body: master_metric + weightage + month + year (no review_id needed)    │
│  ← First call: triggers initialization of ALL rows + creates cycle         │
│  ← Subsequent calls: cycle exists → just updates the score                 │
│  ← Returns: review row with its id (frontend can store it)                 │
└─────────────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────────────┐
│ PUT   /org/<org_id>/users/<user_id>/                                        │
│           tech-execution-project-review/<review_id>                         │
│                                                                             │
│  ← Optional shortcut AFTER first POST (review_id now known)                │
│  ← Body: weightage + comments only                                         │
└─────────────────────────────────────────────────────────────────────────────┘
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
        "master_metric":    review.master_metric.sub_category,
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
# POST  (no review_id — works for new AND existing projects)
# URL:  /org/<org_id>/users/<user_id>/projects/<project_id>/tech-execution-review
# ─────────────────────────────────────────────────────────────────────────────
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_or_update_tech_execution_review(request, org_id, user_id, project_id):
    """
    Body:
    {
        "master_metric": "<master_metric_uuid>",
        "weightage":     "<tech_weightage_uuid>",
        "month":         "February",
        "year":          2026,
        "comments":      "optional"
    }

    Steps:
      1. Validate body fields
      2. ensure_review_initialized() → if new project, creates ALL review rows + cycle
      3. update_or_create the score on the specific metric's review row
      4. Return the saved row (includes review_id for future direct PUTs)
    """
    master_metric_id = request.data.get("master_metric")
    weightage_id     = request.data.get("weightage")
    month            = request.data.get("month")
    year             = request.data.get("year")
    comments         = request.data.get("comments", "")

    if not master_metric_id:
        return build_project_response("TECH-REVIEW-ERROR",
            errors={"message": "master_metric is required."})
    if not weightage_id:
        return build_project_response("TECH-REVIEW-ERROR",
            errors={"message": "weightage is required."})
    if not month:
        return build_project_response("TECH-REVIEW-ERROR",
            errors={"message": "month is required."})
    if not year:
        return build_project_response("TECH-REVIEW-ERROR",
            errors={"message": "year is required."})

    project       = get_object_or_404(Project, id=project_id)
    master_metric = get_object_or_404(TechExecutionMasterMetric,
                                      id=master_metric_id, is_deleted=False)
    weightage     = get_object_or_404(TechWeightage,
                                      id=weightage_id, org_id=org_id, is_deleted=False)

    # ── TRIGGER (idempotent — safe to call every time) ────────────────────────
    ensure_review_initialized(project, org_id, "tech", month, int(year))

    # ── Calculate score ───────────────────────────────────────────────────────
    score_pct = _calc_score(
        weightage.value,
        master_metric.scoring_criteria or 5,
        master_metric.metric_percentage or Decimal("0"),
    )

    # ── Save (row now guaranteed to exist after trigger above) ────────────────
    review, _ = TechExecutionProjectReview.objects.update_or_create(
        project=project,
        master_metric=master_metric,
        month=month,
        year=int(year),
        defaults={
            "org_id":           org_id,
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
# PUT  (review_id known — shortcut for subsequent edits)
# URL: /org/<org_id>/users/<user_id>/tech-execution-project-review/<review_id>
# ─────────────────────────────────────────────────────────────────────────────
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_tech_execution_project_review(request, org_id, user_id, review_id):
    """
    Body:
    {
        "weightage": "<tech_weightage_uuid>",
        "comments":  "optional"
    }
    """
    review = get_object_or_404(TechExecutionProjectReview, id=review_id)

    # Safety net — always safe to call (does nothing if already initialized)
    ensure_review_initialized(
        review.project, org_id, "tech", review.month, review.year
    )

    weightage_id  = request.data.get("weightage")
    comments      = request.data.get("comments", review.comments)
    update_fields = ["comments", "reviewer", "updated_by", "updated_at"]

    if weightage_id:
        weightage = get_object_or_404(TechWeightage,
                                      id=weightage_id, org_id=org_id, is_deleted=False)
        score_pct = _calc_score(
            weightage.value,
            review.master_metric.scoring_criteria or 5,
            review.master_metric.metric_percentage or Decimal("0"),
        )
        review.weightage        = weightage
        review.score            = weightage.value
        review.score_percentage = score_pct
        update_fields += ["weightage", "score", "score_percentage"]

    review.comments   = comments
    review.reviewer   = request.user
    review.updated_by = request.user
    review.save(update_fields=list(set(update_fields)))

    return build_project_response("TECH-REVIEW-002", data=_serialize(review))
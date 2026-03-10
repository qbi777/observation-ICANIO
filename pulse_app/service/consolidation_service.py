# pulse_app/service/consolidation_service.py
"""
Calculates and upserts ProjectConsolidation for a given project + month.
Called automatically after any review update, or triggered via GET.

Score calculations:
  - technical_score  : sum of all TechExecutionProjectReview.score for project + month
  - execution_score  : sum of all ProjectExecutionReview.score for project + month
  - devops_score     : sum of all DevOpsReview.actual_score for project + month
                       normalized to 5-point scale: (actual / max_possible) * 5
"""

from decimal import Decimal
from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview
from pulse_app.model.project_execution_models import ProjectExecutionReview
from pulse_app.model.devops_models import Checklist, DevOpsReview
from pulse_app.model.project_consolidation import ProjectConsolidation

from pulse_app.service.organisation_service import validate_org


def calculate_technical_score(project, month) -> Decimal:
    """
    Sum of all scores across all metrics for this project + month.
    Max possible = sum of scoring_criteria across all metrics.
    Returns normalized score out of 5.
    """
    reviews = TechExecutionProjectReview.objects.filter(
        project=project,
        month=month,
        is_deleted=False
    ).select_related("master_metric")

    total_score    = Decimal("0")
    total_possible = Decimal("0")

    for review in reviews:
        total_score    += Decimal(str(review.score or 0))
        total_possible += Decimal(str(review.master_metric.scoring_criteria or 5))

    if total_possible == 0:
        return Decimal("0")

    # Normalize to 5-point scale
    return round((total_score / total_possible) * Decimal("5"), 2)


def calculate_execution_score(project, month) -> Decimal:
    """
    Sum of weighted_scores across all ProjectExecutionReview for project + month.
    weighted_score is already computed as (score/5) * weight_breakup/100.
    Multiply back to get a score out of 5.
    """
    reviews = ProjectExecutionReview.objects.filter(
        project=project,
        month=month
    )

    total_weighted = sum(Decimal(str(r.weighted_score or 0)) for r in reviews)

    # weighted_score is fraction (0-1 range), scale to 5
    return round(total_weighted * Decimal("5"), 2)


def calculate_devops_score(project, month) -> Decimal:
    """
    Sum of actual_scores / sum of max_scores (checklist.scores) * 5
    Normalized to 5-point scale.
    """
    reviews = DevOpsReview.objects.filter(
        project=project,
        month=month
    ).select_related("checklist")

    total_actual = Decimal("0")
    total_max    = Decimal("0")

    for review in reviews:
        total_actual += Decimal(str(review.actual_score or 0))
        total_max    += Decimal(str(review.checklist.scores or 10))

    if total_max == 0:
        return Decimal("0")

    return round((total_actual / total_max) * Decimal("5"), 2)


def upsert_consolidation(project, org_id, month, summary=None, targets=None):
    """
    Calculates all three scores and upserts ProjectConsolidation.

    targets (optional dict):
        {
            "technical_target": 4.0,
            "execution_target": 5.0,
            "devops_target":    4.0
        }

    Returns the ProjectConsolidation instance.
    """
    validate_org(org_id)
    targets = targets or {}

    technical_score = calculate_technical_score(project, month)
    execution_score = calculate_execution_score(project, month)
    devops_score    = calculate_devops_score(project, month)

    consolidation, created = ProjectConsolidation.objects.get_or_create(
        project=project,
        month=month,
        defaults={
            "org_id":           org_id,
            "summary":          summary,
            "technical_score":  technical_score,
            "technical_target": Decimal(str(targets.get("technical_target", 0))),
            "execution_score":  execution_score,
            "execution_target": Decimal(str(targets.get("execution_target", 0))),
            "devops_score":     devops_score,
            "devops_target":    Decimal(str(targets.get("devops_target", 0))),
        }
    )

    if not created:
        # Always recalculate scores on update
        consolidation.technical_score = technical_score
        consolidation.execution_score = execution_score
        consolidation.devops_score    = devops_score

        if summary is not None:
            consolidation.summary = summary
        if "technical_target" in targets:
            consolidation.technical_target = Decimal(str(targets["technical_target"]))
        if "execution_target" in targets:
            consolidation.execution_target = Decimal(str(targets["execution_target"]))
        if "devops_target" in targets:
            consolidation.devops_target = Decimal(str(targets["devops_target"]))

        consolidation.save(update_fields=[
            "technical_score", "execution_score", "devops_score",
            "summary", "technical_target", "execution_target", "devops_target",
            "updated_at"
        ])

    return consolidation
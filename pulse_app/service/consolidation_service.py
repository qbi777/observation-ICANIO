"""
pulse_app/service/consolidation_service.py

Calculates and upserts ProjectConsolidation for a given project + month.
Called automatically after any review update (tech / PE / devops),
or on-demand via GET consolidation endpoints.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SCORE LOGIC — all three sections produce a score out of 100
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

TECHNICAL EXECUTION
  Each metric has a metric_percentage (all sum to 100).
  Each review stores score_percentage = (weightage_value / scoring_criteria) * metric_percentage.
  technical_score  = SUM(review.score_percentage)          → 0 – 100
  technical_target = SUM(snapshot_metric_percentage) from
                     all initialized TechExecutionProjectReview rows
                     (falls back to master table if not yet initialized) → always ~100

PROJECT EXECUTION
  Each outcome/sub-outcome has a weight_percentage (all sum to 100).
  Each review stores score = weight_percentage if status="yes", else 0.
  execution_score  = SUM(review.score)                     → 0 – 100
  execution_target = SUM(snapshot_weight_percentage) from
                     all initialized ProjectExecutionReview rows  → always ~100

DEVOPS EXECUTION
  Each checklist group has a max_score (e.g. 10).
  Reviewer enters actual_score per audit item; status="No" forces actual_score=0.
  overall_percentage = (SUM(actual_score) / SUM(checklist.max_score)) * 100
  devops_score  = overall_percentage                        → 0 – 100
  devops_target = SUM(checklist.max_score, once per group)
                  normalized to 100                         → always 100

Targets are ALWAYS recalculated and written on every upsert — they are
never left as 0.00 after a review cycle is initialized.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

import logging
from decimal import Decimal, ROUND_HALF_UP

from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric
from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview
from pulse_app.model.project_execution_models import ProjectExecutionReview, ProjectExecutionOutcome, ProjectExecutionSubOutcome
from pulse_app.model.devops_models import DevOpsReview, Checklist
from pulse_app.model.project_consolidation import ProjectConsolidation
from pulse_app.service.organisation_service import validate_org

logger = logging.getLogger(__name__)

_HUNDRED = Decimal("100")
_ZERO    = Decimal("0")
_TWO_DP  = Decimal("0.01")


# ── Section calculators ───────────────────────────────────────────────────────

def calculate_technical_score(project, month: str, year: int) -> Decimal:
    """
    Returns a value in [0, 100].

    score_percentage on each TechExecutionProjectReview is already:
        (weightage_value / scoring_criteria) * metric_percentage

    Summing them gives the earned percentage out of the 100-point target.
    Metrics with no review yet contribute 0 to the earned score.
    """
    reviews = TechExecutionProjectReview.objects.filter(
        project=project,
        month=month,
        year=year,
        is_deleted=False,
    )

    total = sum((Decimal(str(r.score_percentage or 0)) for r in reviews), _ZERO)
    return total.quantize(_TWO_DP, rounding=ROUND_HALF_UP)


def calculate_execution_score(project, month: str, year: int) -> Decimal:
    """
    Returns a value in [0, 100].

    score on each ProjectExecutionReview is:
        weight_percentage   if status == "yes"
        0                   if status == "no"

    All weight_percentages sum to 100 by design, so summing scores
    directly gives the earned percentage out of 100.
    """
    reviews = ProjectExecutionReview.objects.filter(
        project=project,
        month=month,
        year=year,
    )

    total = sum((Decimal(str(r.score or 0)) for r in reviews), _ZERO)
    return total.quantize(_TWO_DP, rounding=ROUND_HALF_UP)


def calculate_devops_score(project, month: str, year: int) -> Decimal:
    """
    Returns a value in [0, 100].

    Each checklist GROUP has a single max_score ceiling (e.g. 10).
    There are N audit items under each group — snapshot_max_score is the
    same value (e.g. 10) for every item in that group.

    CRITICAL: max_score must be counted ONCE per checklist group, not once
    per audit item — otherwise a group with 5 items contributes 50 to the
    denominator instead of 10, producing inflated totals like "470/80".

    overall_percentage = SUM(actual_score per item)
                         ─────────────────────────────  × 100
                         SUM(max_score per GROUP, once)
    """
    reviews = DevOpsReview.objects.filter(
        project=project,
        month=month,
        year=year,
    ).select_related("checklist")

    total_actual    = _ZERO
    seen_checklists = {}  # checklist_id → max_score (counted once per group)

    for review in reviews:
        total_actual += Decimal(str(review.actual_score or 0))

        check_list_id = str(review.checklist_id)
        if check_list_id not in seen_checklists:
            # Record the group ceiling exactly once
            max_score = Decimal(
                str(review.snapshot_max_score)
                if review.snapshot_max_score is not None
                else str(review.checklist.scores or 0)
            )
            seen_checklists[check_list_id] = max_score

    total_max = sum(seen_checklists.values(), _ZERO)

    if total_max == _ZERO:
        return _ZERO

    result = (total_actual / total_max) * _HUNDRED
    return result.quantize(_TWO_DP, rounding=ROUND_HALF_UP)


# ── Target calculators ───────────────────────────────────────────────────────

def calculate_technical_target(project, month: str, year: int) -> Decimal:
    """
    Returns the total possible score for Technical Execution for this cycle.

    Primary source: snapshot_metric_percentage stored on each initialized
    TechExecutionProjectReview row.  These snapshots are set at init time
    and are immutable, so the target is stable even if the master is later edited.

    Fallback (review not yet initialized): sum metric_percentage from the
    master table directly.  Both paths should return ~100 in a well-configured
    setup.
    """
    reviews = TechExecutionProjectReview.objects.filter(
        project=project, month=month, year=year, is_deleted=False,
    )
    if reviews.exists():
        total = sum(
            (Decimal(str(r.snapshot_metric_percentage or 0)) for r in reviews),
            _ZERO,
        )
        return total.quantize(_TWO_DP, rounding=ROUND_HALF_UP)

    # Not yet initialized — read from master
    total = sum(
        (Decimal(str(m.metric_percentage or 0))
         for m in TechExecutionMasterMetric.objects.filter(is_deleted=False)),
        _ZERO,
    )
    return total.quantize(_TWO_DP, rounding=ROUND_HALF_UP)


def calculate_execution_target(project, month: str, year: int) -> Decimal:
    """
    Returns the total possible score for Project Execution for this cycle.

    Primary source: snapshot_weight_percentage from initialized
    ProjectExecutionReview rows.

    Fallback: sum weight_percentage from all active outcomes and sub-outcomes.
    Sub-outcomes override their parent outcome's weight when they exist
    (same logic as the scoring path).
    """
    reviews = ProjectExecutionReview.objects.filter(
        project=project, month=month, year=year,
    )
    if reviews.exists():
        total = sum(
            (Decimal(str(r.snapshot_weight_percentage or 0)) for r in reviews),
            _ZERO,
        )
        return total.quantize(_TWO_DP, rounding=ROUND_HALF_UP)

    # Not yet initialized — read from master
    total = _ZERO
    for outcome in ProjectExecutionOutcome.objects.filter(is_deleted=False):
        subs = ProjectExecutionSubOutcome.objects.filter(outcome=outcome, is_deleted=False)
        if subs.exists():
            for sub in subs:
                total += Decimal(str(sub.weight_percentage or 0))
        else:
            total += Decimal(str(outcome.weight_percentage or 0))
    return total.quantize(_TWO_DP, rounding=ROUND_HALF_UP)


def calculate_devops_target(project, month: str, year: int) -> Decimal:
    """
    Returns the total possible score for DevOps Execution for this cycle,
    expressed as 100 (normalized).

    DevOps max_scores are group ceilings (e.g. 7 groups × 10 = 70 raw points).
    We normalize so the target equals 100, matching the other two sections.

    Primary source: snapshot_max_score from initialized DevOpsReview rows
    (counted once per checklist group).

    Fallback: sum Checklist.scores from the master table.

    Since we always normalize to 100, this function returns Decimal("100.00")
    whenever there is at least one checklist group configured.
    """
    reviews = DevOpsReview.objects.filter(
        project=project, month=month, year=year,
    ).select_related("checklist")

    seen = {}
    for review in reviews:
        check_list_id = str(review.checklist_id)
        if check_list_id not in seen:
            seen[check_list_id] = Decimal(
                str(review.snapshot_max_score)
                if review.snapshot_max_score is not None
                else str(review.checklist.scores or 0)
            )

    if not seen:
        # Fallback to master
        for cl in Checklist.objects.filter(is_deleted=False):
            seen[str(cl.id)] = Decimal(str(cl.scores or 0))

    total_max = sum(seen.values(), _ZERO)
    if total_max == _ZERO:
        return _ZERO
    # Normalize: target is always 100 when there's at least one group
    return _HUNDRED.quantize(_TWO_DP, rounding=ROUND_HALF_UP)


# ── Upsert ────────────────────────────────────────────────────────────────────

def upsert_consolidation(project, org_id, month: str, year: int,
                         summary=None, targets: dict = None):
    """
    Recalculates all three section scores AND targets, then upserts
    ProjectConsolidation.

    Scores and targets are ALWAYS recalculated from live review data —
    they are never left stale.  Targets reflect the sum of metric weights
    from the initialized review rows (snapshot values), so they are stable
    per cycle even if the master data changes later.

    Optional `targets` dict allows overriding a specific section target
    (e.g. a custom goal set by a manager):
        {
            "technical_target": 80,
            "execution_target": 90,
            "devops_target":    75,
        }
    When not supplied the calculated target is used.

    Returns the ProjectConsolidation instance.
    """
    validate_org(org_id)
    targets = targets or {}

    technical_score  = calculate_technical_score(project, month, year)
    execution_score  = calculate_execution_score(project, month, year)
    devops_score     = calculate_devops_score(project, month, year)

    # Targets: calculated from snapshot data, overridable via targets dict
    technical_target = Decimal(str(targets["technical_target"])) if "technical_target" in targets                        else calculate_technical_target(project, month, year)
    execution_target = Decimal(str(targets["execution_target"])) if "execution_target" in targets                        else calculate_execution_target(project, month, year)
    devops_target    = Decimal(str(targets["devops_target"]))    if "devops_target"    in targets                        else calculate_devops_target(project, month, year)

    logger.info(
        "upsert_consolidation project=%s month=%s year=%s "
        "tech=%s/%s exec=%s/%s devops=%s/%s",
        project.id, month, year,
        technical_score, technical_target,
        execution_score, execution_target,
        devops_score,    devops_target,
    )

    # NOTE: ProjectConsolidation.unique_together = ("project", "month") — no year column.
    # year is only used above to scope review queries to the correct cycle.
    consolidation, created = ProjectConsolidation.objects.get_or_create(
        project=project,
        month=month,
        defaults={
            "org_id":            org_id,
            "summary":           summary,
            "technical_score":   technical_score,
            "technical_target":  technical_target,
            "execution_score":   execution_score,
            "execution_target":  execution_target,
            "devops_score":      devops_score,
            "devops_target":     devops_target,
        },
    )

    if not created:
        # Always recalculate — scores AND targets — on every call
        consolidation.technical_score  = technical_score
        consolidation.technical_target = technical_target
        consolidation.execution_score  = execution_score
        consolidation.execution_target = execution_target
        consolidation.devops_score     = devops_score
        consolidation.devops_target    = devops_target

        if summary is not None:
            consolidation.summary = summary

        consolidation.save(update_fields=[
            "technical_score",  "technical_target",
            "execution_score",  "execution_target",
            "devops_score",     "devops_target",
            "summary", "updated_at",
        ])

    return consolidation


# ── Service-specific trigger wrappers ────────────────────────────────────────
# Called from tech_execution_service, project_execution_service, devops_service
# after every review save.  Each wrapper resolves org_id and delegates to
# upsert_consolidation.  Failures are logged but never propagate — a scoring
# error must never break the review save itself.

def _safe_upsert(project, org_id, month: str, year: int, user):
    """Internal helper — logs errors without raising."""
    try:
        consolidation = upsert_consolidation(project, org_id, month, year)
        if user:
            consolidation.updated_by = user
            consolidation.save(update_fields=["updated_by", "updated_at"])
    except Exception as exc:  # noqa: BLE001
        logger.exception(
            "consolidation upsert failed project=%s month=%s year=%s: %s",
            getattr(project, "id", project), month, year, exc,
        )


def update_tech_consolidation(project, org_id, month: str, year: int, user=None):
    """Called by TechExecutionReviewService after every upsert / update."""
    _safe_upsert(project, org_id, month, year, user)


def update_pe_consolidation(project, org_id, month: str, year: int, user=None):
    """Called by PEReviewService after every upsert / update."""
    _safe_upsert(project, org_id, month, year, user)


def update_devops_consolidation(project, org_id, month: str, year: int, user=None):
    """Called by DevOpsReviewService after every upsert / update."""
    _safe_upsert(project, org_id, month, year, user)
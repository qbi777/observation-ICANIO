"""
pulse_app/service/project_execution_service.py

All Project Execution business logic and DB access.
Controllers validate input via serializers and pass serializer.validated_data as a single dict.
Service unpacks the dict here — field names are owned by the service layer.
"""
import logging
from decimal import Decimal, ROUND_HALF_UP
from django.db import transaction
from django.shortcuts import get_object_or_404

from pulse_app.constants.project.project_codes import ProjectCodes
from pulse_app.constants.project.pe_codes import PECodes
from pulse_app.model.project_execution_models import (
    ProjectExecutionCategory,
    ProjectExecutionOutcome,
    ProjectExecutionSubOutcome,
    ProjectExecutionReview,
)
from pulse_app.model.project_review_cycle import ProjectReviewCycle
from pulse_app.model.project_reviewer import ProjectReviewer
from pulse_app.utils.exception_handler import AppException
from pulse_app.utils.trigger_review_initialization import ensure_review_initialized

logger = logging.getLogger(__name__)


def _calc_pe_score(status, snapshot_weight_percentage):
    """
    Binary scoring for Project Execution reviews.
      yes → score = snapshot_weight_percentage  (earned the full weight)
      no  → score = 0
    weighted_score = score / 100  (normalised 0–1 contribution)
    """
    if status == "yes" and snapshot_weight_percentage is not None:
        score = Decimal(str(snapshot_weight_percentage))
    else:
        score = Decimal("0")
    weighted_score = (score / Decimal("100")).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    return score, weighted_score


# ── Initialization ────────────────────────────────────────────────────────────

def initialize_project_execution(project):
    """
    Seed ProjectExecutionReview rows for a project from current master data.
    Called once when a review cycle is first initialized.
    """
    categories = ProjectExecutionCategory.objects.filter(is_deleted=False)
    for category in categories:
        outcomes = category.outcomes.filter(is_deleted=False)
        for outcome in outcomes:
            sub_outcomes = outcome.sub_outcomes.filter(is_deleted=False)
            if sub_outcomes.exists():
                for sub in sub_outcomes:
                    ProjectExecutionReview.objects.create(
                        project=project, category=category,
                        outcome=outcome, sub_outcome=sub,
                    )
            else:
                ProjectExecutionReview.objects.create(
                    project=project, category=category, outcome=outcome,
                )


# ── Helpers ───────────────────────────────────────────────────────────────────

# ── Category ──────────────────────────────────────────────────────────────────

class PECategoryService:

    @staticmethod
    def create(org_id, data: dict, user):
        """data = PECategoryCreateSerializer.validated_data"""
        name              = data["name"]
        weight_percentage = data.get("weight_percentage")

        if not name:
            raise AppException(ProjectCodes.PECategory.Error)
        if ProjectExecutionCategory.objects.filter(org_id=org_id, name=name, is_deleted=False).exists():
            raise AppException(ProjectCodes.PECategory.Duplicate)

        with transaction.atomic():
            category = ProjectExecutionCategory.objects.create(
                org_id=org_id, name=name, weight_percentage=weight_percentage,
                created_by=user, updated_by=user,
            )
        logger.info("PECategoryService.create org=%s name=%s", org_id, name)
        return {"id": str(category.id), "name": category.name, "weight_percentage": category.weight_percentage}

    @staticmethod
    def update(category_id, org_id, data: dict, user):
        """data = PECategoryUpdateSerializer.validated_data"""
        name              = data["name"]
        weight_percentage = data.get("weight_percentage")

        category = get_object_or_404(ProjectExecutionCategory, id=category_id, is_deleted=False)
        if name != category.name:
            if ProjectExecutionCategory.objects.filter(
                org_id=org_id, name=name, is_deleted=False
            ).exclude(id=category_id).exists():
                raise AppException(ProjectCodes.PECategory.Duplicate)
        category.name              = name
        category.weight_percentage = weight_percentage
        category.updated_by        = user
        category.save(update_fields=["name", "weight_percentage", "updated_by", "updated_at"])
        logger.info("PECategoryService.update id=%s", category_id)
        return {"id": str(category.id), "name": category.name, "weight_percentage": category.weight_percentage}

    @staticmethod
    def delete(category_id, user):
        category = get_object_or_404(ProjectExecutionCategory, id=category_id, is_deleted=False)
        with transaction.atomic():
            outcome_ids = list(
                ProjectExecutionOutcome.objects.filter(
                    category=category, is_deleted=False
                ).values_list("id", flat=True)
            )
            ProjectExecutionSubOutcome.objects.filter(
                outcome_id__in=outcome_ids, is_deleted=False
            ).update(is_deleted=True)
            ProjectExecutionOutcome.objects.filter(
                category=category, is_deleted=False
            ).update(is_deleted=True)
            category.is_deleted = True
            category.updated_by = user
            category.save(update_fields=["is_deleted", "updated_by", "updated_at"])
        logger.info("PECategoryService.delete id=%s", category_id)
        return {"id": str(category.id)}


# ── Outcome ───────────────────────────────────────────────────────────────────

class PEOutcomeService:

    @staticmethod
    def create(org_id, data: dict, user):
        """data = PEOutcomeCreateSerializer.validated_data"""
        category_id       = data["category"]
        name              = data["name"]
        weight_percentage = data.get("weight_percentage")

        category = get_object_or_404(ProjectExecutionCategory, id=category_id, is_deleted=False)
        if ProjectExecutionOutcome.objects.filter(category=category, name=name, is_deleted=False).exists():
            raise AppException(ProjectCodes.PEOutcome.Duplicate)

        with transaction.atomic():
            outcome = ProjectExecutionOutcome.objects.create(
                org_id=org_id, category=category, name=name,
                weight_percentage=weight_percentage, created_by=user, updated_by=user,
            )
        logger.info("PEOutcomeService.create category=%s name=%s", category_id, name)
        return {"id": str(outcome.id), "name": outcome.name, "category_id": str(category.id)}

    @staticmethod
    def update(outcome_id, data: dict, user):
        """data = PEOutcomeUpdateSerializer.validated_data"""
        outcome                    = get_object_or_404(ProjectExecutionOutcome, id=outcome_id, is_deleted=False)
        outcome.name               = data["name"]
        outcome.weight_percentage  = data.get("weight_percentage")
        outcome.updated_by         = user
        outcome.save(update_fields=["name", "weight_percentage", "updated_by", "updated_at"])
        logger.info("PEOutcomeService.update id=%s", outcome_id)
        return {"id": str(outcome.id), "name": outcome.name}

    @staticmethod
    def delete(outcome_id, user):
        outcome = get_object_or_404(ProjectExecutionOutcome, id=outcome_id, is_deleted=False)
        with transaction.atomic():
            ProjectExecutionSubOutcome.objects.filter(
                outcome=outcome, is_deleted=False
            ).update(is_deleted=True)
            outcome.is_deleted = True
            outcome.updated_by = user
            outcome.save(update_fields=["is_deleted", "updated_by", "updated_at"])
        logger.info("PEOutcomeService.delete id=%s", outcome_id)
        return {"id": str(outcome.id)}


# ── Sub-Outcome ───────────────────────────────────────────────────────────────

class PESubOutcomeService:

    @staticmethod
    def create(org_id, data: dict, user):
        """data = PESubOutcomeCreateSerializer.validated_data"""
        outcome_id        = data["outcome"]
        name              = data["name"]
        weight_percentage = data.get("weight_percentage")

        outcome = get_object_or_404(ProjectExecutionOutcome, id=outcome_id, is_deleted=False)
        if ProjectExecutionSubOutcome.objects.filter(outcome=outcome, name=name, is_deleted=False).exists():
            raise AppException(ProjectCodes.PESubOutcome.Duplicate)

        with transaction.atomic():
            sub = ProjectExecutionSubOutcome.objects.create(
                org_id=org_id, outcome=outcome, name=name,
                weight_percentage=weight_percentage, created_by=user, updated_by=user,
            )
        logger.info("PESubOutcomeService.create outcome=%s name=%s", outcome_id, name)
        return {"id": str(sub.id), "name": sub.name, "outcome_id": str(outcome.id)}

    @staticmethod
    def update(sub_outcome_id, data: dict, user):
        """data = PESubOutcomeUpdateSerializer.validated_data"""
        sub                    = get_object_or_404(ProjectExecutionSubOutcome, id=sub_outcome_id, is_deleted=False)
        sub.name               = data["name"]
        sub.weight_percentage  = data.get("weight_percentage")
        sub.updated_by         = user
        sub.save(update_fields=["name", "weight_percentage", "updated_by", "updated_at"])
        logger.info("PESubOutcomeService.update id=%s", sub_outcome_id)
        return {"id": str(sub.id), "name": sub.name}

    @staticmethod
    def delete(sub_outcome_id, user):
        sub             = get_object_or_404(ProjectExecutionSubOutcome, id=sub_outcome_id, is_deleted=False)
        sub.is_deleted  = True
        sub.updated_by  = user
        sub.save(update_fields=["is_deleted", "updated_by", "updated_at"])
        logger.info("PESubOutcomeService.delete id=%s", sub_outcome_id)
        return {"id": str(sub.id)}


# ── Review ────────────────────────────────────────────────────────────────────

class PEReviewService:

    @staticmethod
    def upsert_review(project, org_id, data: dict, user):
        """data = PEReviewCreateSerializer.validated_data"""
        outcome_id     = data["outcome"]
        sub_outcome_id = data.get("sub_outcome")
        status         = data["status"]
        month          = data["month"]
        year           = int(data["year"])
        comments       = data.get("comments", "")

        outcome     = get_object_or_404(ProjectExecutionOutcome, id=outcome_id, is_deleted=False)
        sub_outcome = None
        if sub_outcome_id:
            sub_outcome = get_object_or_404(ProjectExecutionSubOutcome, id=sub_outcome_id, is_deleted=False)

        ensure_review_initialized(project, org_id, "project_execution", month, year)

        # Fetch the initialised row to get the snapshot weight percentage
        existing = ProjectExecutionReview.objects.filter(
            project=project, outcome=outcome, sub_outcome=sub_outcome,
            month=month, year=year,
        ).first()
        snapshot_weight = (
            existing.snapshot_weight_percentage
            if existing and existing.snapshot_weight_percentage is not None
            else (
                sub_outcome.weight_percentage if sub_outcome
                else outcome.weight_percentage
            )
        )

        score, weighted_score = _calc_pe_score(status, snapshot_weight)

        review, _ = ProjectExecutionReview.objects.update_or_create(
            project=project, outcome=outcome, sub_outcome=sub_outcome,
            month=month, year=year,
            defaults={
                "status":         status,
                "score":          score,
                "weighted_score": weighted_score,
                "comments":       comments,
                "reviewer":       user,
                "updated_by":     user,
            },
        )
        logger.info(
            "PEReviewService.upsert project=%s outcome=%s status=%s score=%s",
            project.id, outcome_id, status, score,
        )
        # Keep consolidation table in sync
        from pulse_app.service.consolidation_service import update_pe_consolidation
        update_pe_consolidation(project, org_id, month, year, user)
        return {"id": str(review.id), "score": float(review.score), "weighted_score": float(review.weighted_score)}

    @staticmethod
    def update_review(review_id, data: dict, user):
        """data = PEReviewUpdateSerializer.validated_data"""
        review  = get_object_or_404(ProjectExecutionReview, id=review_id)
        status  = data["status"]

        score, weighted_score = _calc_pe_score(status, review.snapshot_weight_percentage)

        review.status         = status
        review.score          = score
        review.weighted_score = weighted_score
        review.comments       = data.get("comments", "")
        review.reviewer       = user
        review.updated_by     = user
        review.save(update_fields=["status", "score", "weighted_score", "comments", "reviewer", "updated_by", "updated_at"])
        logger.info("PEReviewService.update_review id=%s status=%s score=%s", review_id, status, score)
        # Keep consolidation table in sync
        from pulse_app.service.consolidation_service import update_pe_consolidation
        update_pe_consolidation(review.project, str(review.project.organization_id), review.month, review.year, user)
        return {"id": str(review.id), "score": float(review.score), "weighted_score": float(review.weighted_score)}

    @staticmethod
    def get_execution_tree(project, org_id, month, year):
        cycle          = ProjectReviewCycle.objects.filter(
            project=project, review_type="project_execution", month=month, year=year
        ).first()
        review_started = cycle is not None

        reviewer_obj  = ProjectReviewer.objects.filter(project=project).select_related("project_execution").first()
        reviewer_user = reviewer_obj.project_execution if reviewer_obj else None
        reviewer_data = (
            {"id": str(reviewer_user.id), "name": f"{reviewer_user.first_name} {reviewer_user.last_name}".strip()}
            if reviewer_user else None
        )

        review_map = {}
        if review_started:
            reviews = ProjectExecutionReview.objects.filter(
                project=project, month=month, year=year
            )
            for r in reviews:
                key = (str(r.outcome_id), str(r.sub_outcome_id) if r.sub_outcome_id else None)
                review_map[key] = r

        categories = ProjectExecutionCategory.objects.filter(org_id=org_id, is_deleted=False)
        data         = []
        total_score  = 0.0
        total_target = 0.0

        for category in categories:
            outcomes      = ProjectExecutionOutcome.objects.filter(category=category, is_deleted=False)
            outcomes_data = []
            for outcome in outcomes:
                sub_outcomes = ProjectExecutionSubOutcome.objects.filter(outcome=outcome, is_deleted=False)
                if sub_outcomes.exists():
                    sub_outcomes_data = []
                    for sub in sub_outcomes:
                        r = review_map.get((str(outcome.id), str(sub.id)))
                        if r:
                            total_score  += float(r.score)
                            total_target += float(r.snapshot_weight_percentage) if r.snapshot_weight_percentage is not None else 0.0
                        else:
                            total_target += float(sub.weight_percentage)
                        sub_outcomes_data.append({
                            "id":               str(sub.id),
                            "name":             sub.name,
                            "weight_percentage": float(sub.weight_percentage),
                            "review": {
                                "id":               str(r.id),
                                "status":           r.status,
                                "score":            float(r.score),
                                "weighted_score":   float(r.weighted_score),
                                "weight_percentage": float(r.snapshot_weight_percentage) if r.snapshot_weight_percentage is not None else None,
                                "comments":         r.comments,
                            } if r else None,
                        })
                    outcomes_data.append({
                        "id":               str(outcome.id),
                        "name":             outcome.name,
                        "weight_percentage": float(outcome.weight_percentage),
                        "sub_outcomes":     sub_outcomes_data,
                        "review":           None,
                    })
                else:
                    r = review_map.get((str(outcome.id), None))
                    if r:
                        total_score  += float(r.score)
                        total_target += float(r.snapshot_weight_percentage) if r.snapshot_weight_percentage is not None else 0.0
                    else:
                        total_target += float(outcome.weight_percentage)
                    outcomes_data.append({
                        "id":               str(outcome.id),
                        "name":             outcome.name,
                        "weight_percentage": float(outcome.weight_percentage),
                        "sub_outcomes":     [],
                        "review": {
                            "id":               str(r.id),
                            "status":           r.status,
                            "score":            float(r.score),
                            "weighted_score":   float(r.weighted_score),
                            "weight_percentage": float(r.snapshot_weight_percentage) if r.snapshot_weight_percentage is not None else None,
                            "comments":         r.comments,
                        } if r else None,
                    })
            data.append({
                "id":               str(category.id),
                "name":             category.name,
                "weight_percentage": float(category.weight_percentage),
                "outcomes":         outcomes_data,
            })

        return {
            "org_id":         str(org_id),
            "project_id":     str(project.id),
            "project_name":   project.name,
            "month":          month,
            "year":           year,
            "review_started": review_started,
            "cycle_status":   cycle.status if cycle else None,
            "reviewer":       reviewer_data,
            # total_score  = sum of scores for answered items (yes → weight%, no → 0)
            # total_target = sum of all weight_percentages (= 100 by design)
            "total_score":    round(total_score, 2),
            "total_target":   round(total_target, 2),
            "overall_percentage": round((total_score / total_target) * 100, 2) if total_target else 0.0,
            "data":           data,
        }
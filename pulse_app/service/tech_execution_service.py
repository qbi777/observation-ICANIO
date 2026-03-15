"""
pulse_app/service/tech_execution_service.py

All tech execution business logic and DB access.
Controllers validate input via serializers and pass serializer.validated_data as a single dict.
Service unpacks the dict here — field names are owned by the service layer.
"""
import logging
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.shortcuts import get_object_or_404

from pulse_app.constants.project import ProjectCodes, TechCodes
from pulse_app.model.project_review_cycle import ProjectReviewCycle
from pulse_app.model.project_reviewer import ProjectReviewer
from pulse_app.model.tech_execution_master_category import TechExecutionMasterCategory
from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric
from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview
from pulse_app.model.tech_weightage import TechWeightage
from pulse_app.service.organisation_service import validate_org
from pulse_app.utils.exception_handler import AppException
from pulse_app.utils.trigger_review_initialization import ensure_review_initialized

logger = logging.getLogger(__name__)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _calc_score(weightage_value, scoring_criteria, metric_percentage):
    # Default scoring scale is 0–5; treat 0 or None as 5 (never divide by zero)
    sc = int(scoring_criteria) if scoring_criteria else 5
    if sc == 0:
        sc = 5
    result = (
        Decimal(str(weightage_value))
        / Decimal(str(sc))
        * Decimal(str(metric_percentage))
    )
    return result.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _serialize_review(review):
    return {
        "id":                str(review.id),
        "project_id":        str(review.project_id),
        "master_metric_id":  str(review.master_metric_id),
        "category":          review.snapshot_category_name,
        "metric":            review.snapshot_sub_category,
        "metric_percentage": float(review.snapshot_metric_percentage) if review.snapshot_metric_percentage else None,
        "scoring_criteria":  review.snapshot_scoring_criteria,
        "month":             review.month,
        "year":              review.year,
        "weightage": {
            "id":    str(review.weightage.id),
            "value": review.weightage.value,
            "label": review.weightage.label,
        } if review.weightage else None,
        "score":             float(review.score),
        "score_percentage":  float(review.score_percentage),
        "comments":          review.comments,
    }


# ── Category ──────────────────────────────────────────────────────────────────

class TechCategoryService:

    @staticmethod
    def create(org_id, data: dict, user):
        """data = TechCategoryCreateSerializer.validated_data"""
        validate_org(org_id)
        name = data["name"].strip()
        if not name:
            raise AppException(TechCodes.Validation.TECH_CATEGORY_ERROR)
        if TechExecutionMasterCategory.objects.filter(org_id=org_id, name=name, is_deleted=False).exists():
            raise AppException(TechCodes.Validation.TECH_CATEGORY_DUPLICATE)
        with transaction.atomic():
            category = TechExecutionMasterCategory.objects.create(
                org_id=org_id, name=name, created_by=user, updated_by=user,
            )
        logger.info("TechCategoryService.create org=%s name=%s", org_id, name)
        return {"id": str(category.id), "name": category.name}

    @staticmethod
    def update(category_id, org_id, data: dict, user):
        """data = TechCategoryUpdateSerializer.validated_data"""
        validate_org(org_id)
        name     = data["name"].strip()
        category = get_object_or_404(TechExecutionMasterCategory, id=category_id, is_deleted=False)
        old_name = category.name
        if name != old_name:
            if TechExecutionMasterCategory.objects.filter(
                org_id=org_id, name=name, is_deleted=False
            ).exclude(id=category_id).exists():
                raise AppException(TechCodes.Validation.TECH_CATEGORY_DUPLICATE)
        category.name       = name
        category.updated_by = user
        category.save(update_fields=["name", "updated_by", "updated_at"])
        affected = TechExecutionProjectReview.objects.filter(snapshot_category_name=old_name).count()
        logger.info("TechCategoryService.update id=%s", category_id)
        return {
            "id":   str(category.id),
            "name": category.name,
            "snapshot_note": (
                f"{affected} existing review row(s) still reference '{old_name}' in their snapshots."
            ) if affected > 0 else None,
        }

    @staticmethod
    def delete(category_id, user):
        category = get_object_or_404(TechExecutionMasterCategory, id=category_id, is_deleted=False)
        with transaction.atomic():
            metrics_deleted = TechExecutionMasterMetric.objects.filter(
                category=category, is_deleted=False
            ).update(is_deleted=True)
            category.is_deleted = True
            category.updated_by = user
            category.save(update_fields=["is_deleted", "updated_by", "updated_at"])
        logger.info("TechCategoryService.delete id=%s", category_id)
        return {
            "id":              str(category.id),
            "metrics_deleted": metrics_deleted,
            "snapshot_note":   "Existing review rows retain their snapshots.",
        }


# ── Metric ────────────────────────────────────────────────────────────────────

class TechMetricService:

    @staticmethod
    def create(org_id, data: dict, user):
        """data = TechMetricCreateSerializer.validated_data"""
        validate_org(org_id)
        category_id      = data["category"]
        sub_category     = data["sub_category"].strip()
        metric_pct       = data["metric_percentage"]
        scoring_criteria = data.get("scoring_criteria", 5)
        weight_pct       = data.get("weight_percentage")

        category = get_object_or_404(TechExecutionMasterCategory, id=category_id, is_deleted=False)
        if TechExecutionMasterMetric.objects.filter(
            category=category, sub_category=sub_category, is_deleted=False
        ).exists():
            raise AppException(TechCodes.Validation.TECH_METRIC_DUPLICATE)

        with transaction.atomic():
            metric = TechExecutionMasterMetric.objects.create(
                org_id=org_id,
                category=category,
                sub_category=sub_category,
                metric_percentage=metric_pct,
                scoring_criteria=scoring_criteria,
                weight_percentage=weight_pct,
                created_by=user,
                updated_by=user,
            )
        logger.info("TechMetricService.create category=%s sub=%s", category_id, sub_category)
        return {
            "id":               str(metric.id),
            "category_id":      str(category.id),
            "sub_category":     metric.sub_category,
            "metric_percentage": float(metric.metric_percentage),
            "scoring_criteria": metric.scoring_criteria or 5,
            "weight_percentage": metric.weight_percentage,
        }

    @staticmethod
    def update(metric_id, data: dict, user):
        """data = TechMetricUpdateSerializer.validated_data"""
        metric           = get_object_or_404(TechExecutionMasterMetric, id=metric_id, is_deleted=False)
        metric.sub_category      = data["sub_category"].strip()
        metric.metric_percentage = data["metric_percentage"]
        metric.scoring_criteria  = data.get("scoring_criteria", metric.scoring_criteria)
        metric.weight_percentage = data.get("weight_percentage", metric.weight_percentage)
        metric.updated_by        = user
        metric.save(update_fields=[
            "sub_category", "metric_percentage", "scoring_criteria",
            "weight_percentage", "updated_by", "updated_at",
        ])
        logger.info("TechMetricService.update id=%s", metric_id)
        return {
            "id":               str(metric.id),
            "category_id":      str(metric.category.id),
            "sub_category":     metric.sub_category,
            "metric_percentage": float(metric.metric_percentage),
            "scoring_criteria": metric.scoring_criteria or 5,
            "weight_percentage": metric.weight_percentage,
        }

    @staticmethod
    def delete(metric_id, user):
        metric            = get_object_or_404(TechExecutionMasterMetric, id=metric_id, is_deleted=False)
        metric.is_deleted = True
        metric.updated_by = user
        metric.save(update_fields=["is_deleted", "updated_by", "updated_at"])
        logger.info("TechMetricService.delete id=%s", metric_id)
        return {"id": str(metric.id), "snapshot_note": "Existing review rows retain their snapshots."}


# ── Review ────────────────────────────────────────────────────────────────────

class TechReviewService:

    @staticmethod
    def delete_review(review_id, user):
        review            = get_object_or_404(TechExecutionProjectReview, id=review_id, is_deleted=False)
        review.is_deleted = True
        review.updated_by = user
        review.save(update_fields=["is_deleted", "updated_by", "updated_at"])
        logger.info("TechReviewService.delete id=%s", review_id)
        return {"id": str(review.id)}

    @staticmethod
    def upsert_review(project, org_id, data: dict, user):
        """data = TechReviewCreateSerializer.validated_data"""
        validate_org(org_id)
        master_metric_id = data["master_metric"]
        weightage_id     = data["weightage"]
        month            = data["month"]
        year             = int(data["year"])
        comments         = data.get("comments", "")

        master_metric = get_object_or_404(TechExecutionMasterMetric, id=master_metric_id, is_deleted=False)
        weightage     = get_object_or_404(
            TechWeightage, id=weightage_id, org_id=project.organization_id, is_deleted=False
        )
        ensure_review_initialized(project, org_id, "tech", month, year)

        existing          = TechExecutionProjectReview.objects.filter(
            project=project, master_metric=master_metric, month=month, year=year
        ).first()
        scoring_criteria  = (
            existing.snapshot_scoring_criteria
            if existing and existing.snapshot_scoring_criteria
            else (master_metric.scoring_criteria or 5)
        )
        metric_percentage = (
            existing.snapshot_metric_percentage
            if existing and existing.snapshot_metric_percentage
            else master_metric.metric_percentage or Decimal("0")
        )
        score_pct = _calc_score(weightage.value, scoring_criteria, metric_percentage)

        review, _ = TechExecutionProjectReview.objects.update_or_create(
            project=project, master_metric=master_metric, month=month, year=year,
            defaults={
                "weightage":        weightage,
                "score":            weightage.value,
                "score_percentage": score_pct,
                "comments":         comments,
                "reviewer":         user,
                "updated_by":       user,
            },
        )
        logger.info("TechReviewService.upsert project=%s metric=%s month=%s", project.id, master_metric_id, month)
        # Keep consolidation table in sync
        from pulse_app.service.consolidation_service import update_tech_consolidation
        update_tech_consolidation(project, org_id, month, year, user)
        return _serialize_review(review)

    @staticmethod
    def update_review(review_id, org_id, data: dict, user):
        """data = TechReviewUpdateSerializer.validated_data"""
        validate_org(org_id)
        weightage_id  = data.get("weightage")
        comments      = data.get("comments", "")

        review        = get_object_or_404(TechExecutionProjectReview, id=review_id, is_deleted=False)
        update_fields = ["comments", "reviewer", "updated_by", "updated_at"]

        if weightage_id:
            weightage         = get_object_or_404(TechWeightage, id=weightage_id, org_id=org_id, is_deleted=False)
            scoring_criteria  = review.snapshot_scoring_criteria  or 5
            metric_percentage = review.snapshot_metric_percentage or Decimal("0")
            score_pct         = _calc_score(weightage.value, scoring_criteria, metric_percentage)
            review.weightage        = weightage
            review.score            = weightage.value
            review.score_percentage = score_pct
            update_fields          += ["weightage", "score", "score_percentage"]

        review.comments   = comments
        review.reviewer   = user
        review.updated_by = user
        review.save(update_fields=list(set(update_fields)))
        logger.info("TechReviewService.update_review id=%s", review_id)
        # Keep consolidation table in sync
        from pulse_app.service.consolidation_service import update_tech_consolidation
        update_tech_consolidation(review.project, org_id, review.month, review.year, user)
        return _serialize_review(review)

    @staticmethod
    def get_execution_tree(project, org_id, month, year):
        validate_org(org_id)
        cycle          = ProjectReviewCycle.objects.filter(
            project=project, review_type="tech", month=month, year=year
        ).first()
        review_started = cycle is not None

        reviewer_obj  = ProjectReviewer.objects.filter(project=project).select_related("tech_execution").first()
        reviewer_user = reviewer_obj.tech_execution if reviewer_obj else None
        reviewer_data = (
            {"id": str(reviewer_user.id), "name": f"{reviewer_user.first_name} {reviewer_user.last_name}".strip()}
            if reviewer_user else None
        )

        review_map = {}
        if review_started:
            reviews    = TechExecutionProjectReview.objects.filter(
                project=project, month=month, year=year, is_deleted=False
            ).select_related("weightage")
            review_map = {str(r.master_metric_id): r for r in reviews}

        categories  = TechExecutionMasterCategory.objects.filter(org_id=org_id, is_deleted=False)
        total_score  = 0.0
        total_target = 0.0
        data         = []

        for category in categories:
            metrics      = TechExecutionMasterMetric.objects.filter(category=category, is_deleted=False)
            metrics_data = []
            for metric in metrics:
                # total_target = sum of ALL metric_percentages (= 100 by design)
                total_target += float(metric.metric_percentage)
                review = review_map.get(str(metric.id))
                if review:
                    entry = {
                        "id":               str(metric.id),
                        "sub_category":     review.snapshot_sub_category or metric.sub_category,
                        "metric_percentage": float(review.snapshot_metric_percentage) if review.snapshot_metric_percentage is not None else float(metric.metric_percentage),
                        "scoring_criteria": review.snapshot_scoring_criteria or metric.scoring_criteria or 5,
                        "category_name":    review.snapshot_category_name or category.name,
                        "review": {
                            "id": str(review.id),
                            "weightage": {
                                "id":    str(review.weightage.id),
                                "value": review.weightage.value,
                                "label": review.weightage.label,
                            } if review.weightage else None,
                            "score":            float(review.score),
                            "score_percentage": float(review.score_percentage),
                            "comments":         review.comments,
                        },
                    }
                    total_score += float(review.score_percentage)
                else:
                    entry = {
                        "id":               str(metric.id),
                        "sub_category":     metric.sub_category,
                        "metric_percentage": float(metric.metric_percentage),
                        "scoring_criteria": metric.scoring_criteria or 5,
                        "category_name":    category.name,
                        "review":           None,
                    }
                metrics_data.append(entry)
            data.append({"id": str(category.id), "name": category.name, "metrics": metrics_data})

        return {
            "org_id":                 str(org_id),
            "project_id":             str(project.id),
            "project_name":           project.name,
            "month":                  month,
            "year":                   year,
            "review_started":         review_started,
            "cycle_status":           cycle.status if cycle else None,
            "reviewer":               reviewer_data,
            # total_score_percentage = earned score so far (sum of score_percentage for reviewed metrics)
            # total_target           = sum of all metric_percentages (= 100 by design)
            "total_score_percentage": round(total_score, 2),
            "total_target":           round(total_target, 2),
            "overall_percentage":     round((total_score / total_target) * 100, 2) if total_target else 0.0,
            "data":                   data,
        }
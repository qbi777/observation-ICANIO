from datetime import datetime
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError

from pulse_app.model.project import Project
from pulse_app.model.tech_execution_master_category import TechExecutionMasterCategory
from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric
from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview
from pulse_app.model.project_reviewer import ProjectReviewer

from pulse_app.serializers.tech_execution_master_category_serializer import TechExecutionMasterCategorySerializer
from pulse_app.serializers.tech_execution_master_metric_serializer import TechExecutionMasterMetricSerializer
from pulse_app.serializers.tech_execution_project_review_serializer import TechExecutionProjectReviewSerializer

from pulse_app.utils.initialize_tech_execution_reviews import initialize_tech_execution_reviews
from pulse_app.utils.project_response import build_project_response


# ─────────────────────────────────────────────────────────────────────────────
# CATEGORY — CREATE
# ─────────────────────────────────────────────────────────────────────────────
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_tech_execution_master_category(request, org_id, user_id):
    serializer = TechExecutionMasterCategorySerializer(
        data=request.data,
        context={"request": request, "org_id": org_id}
    )
    try:
        with transaction.atomic():
            serializer.is_valid(raise_exception=True)
            category = serializer.save()
            return build_project_response(
                "TECH-CATEGORY-001",
                data={"id": str(category.id), "name": category.name}
            )
    except ValidationError as e:
        detail = e.detail
        if isinstance(detail, dict) and "name" in detail:
            return build_project_response(
                "TECH-CATEGORY-DUPLICATE",
                errors={"message": str(detail["name"][0])}
            )
        return build_project_response("TECH-CATEGORY-ERROR", errors=str(detail))
    except Exception as e:
        return build_project_response("TECH-CATEGORY-ERROR", errors=str(e))


# ─────────────────────────────────────────────────────────────────────────────
# CATEGORY — UPDATE
# ─────────────────────────────────────────────────────────────────────────────
@api_view(['PUT'])
@permission_classes([IsAuthenticated])
def update_tech_execution_master_category(request, org_id, user_id, category_id):
    category = get_object_or_404(TechExecutionMasterCategory, id=category_id, is_deleted=False)
    serializer = TechExecutionMasterCategorySerializer(
        category, data=request.data, partial=True,
        context={"request": request, "org_id": org_id}
    )
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return build_project_response(
        "TECH-CATEGORY-002",
        data={"id": str(category.id), "name": category.name}
    )


# ─────────────────────────────────────────────────────────────────────────────
# CATEGORY — DELETE
# ─────────────────────────────────────────────────────────────────────────────
@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_tech_execution_master_category(request, org_id, user_id, category_id):
    category = get_object_or_404(TechExecutionMasterCategory, id=category_id, is_deleted=False)
    category.is_deleted = True
    category.updated_by = request.user
    category.save(update_fields=["is_deleted", "updated_by", "updated_at"])
    return build_project_response("TECH-CATEGORY-003", data={"id": str(category.id)})


# ─────────────────────────────────────────────────────────────────────────────
# METRIC — CREATE
# Duplicate check done HERE in controller before serializer runs
# ─────────────────────────────────────────────────────────────────────────────
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_tech_execution_master_metric(request, org_id, user_id):

    # ── Duplicate check BEFORE serializer ────────────────────────────────────
    category_id = request.data.get("category")
    sub_category = str(request.data.get("sub_category", "")).strip()

    if category_id and sub_category:
        duplicate = TechExecutionMasterMetric.objects.filter(
            category_id=category_id,
            sub_category=sub_category,
            is_deleted=False
        ).first()

        if duplicate:
            return build_project_response(
                "TECH-METRIC-DUPLICATE",
                errors={
                    "message": f"A metric with sub-category '{sub_category}' already exists under this category.",
                    "existing_id": str(duplicate.id),
                }
            )

    # ── Proceed with creation ─────────────────────────────────────────────────
    serializer = TechExecutionMasterMetricSerializer(
        data=request.data,
        context={"request": request, "org_id": org_id}
    )
    try:
        with transaction.atomic():
            serializer.is_valid(raise_exception=True)
            metric = serializer.save()
            return build_project_response(
                "TECH-METRIC-001",
                data={
                    "id": str(metric.id),
                    "sub_category": metric.sub_category,
                    "category_id": str(metric.category.id),
                    "metric_percentage": float(metric.metric_percentage),
                    "weight_percentage": metric.weight_percentage,
                    "scoring_criteria": metric.scoring_criteria,
                }
            )

    except ValidationError as e:
        return build_project_response(
            "TECH-METRIC-VALIDATION",
            errors=e.detail
        )

    except Exception as e:
        return build_project_response(
            "TECH-METRIC-ERROR",
            errors=str(e)
        )

# ─────────────────────────────────────────────────────────────────────────────
# METRIC — UPDATE
# ─────────────────────────────────────────────────────────────────────────────
@api_view(['PUT'])
@permission_classes([IsAuthenticated])
def update_tech_execution_master_metric(request, org_id, user_id, metric_id):
    metric = get_object_or_404(TechExecutionMasterMetric, id=metric_id, is_deleted=False)
    serializer = TechExecutionMasterMetricSerializer(
        metric, data=request.data, partial=True,
        context={"request": request, "org_id": org_id}
    )
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return build_project_response(
        "TECH-METRIC-002",
        data={
            "id": str(metric.id),
            "sub_category": metric.sub_category,
            "metric_percentage": float(metric.metric_percentage),
            "weight_percentage": metric.weight_percentage,
            "scoring_criteria": metric.scoring_criteria,
            "category_id": str(metric.category.id),
        }
    )


# ─────────────────────────────────────────────────────────────────────────────
# METRIC — DELETE
# ─────────────────────────────────────────────────────────────────────────────
@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_tech_execution_master_metric(request, org_id, user_id, metric_id):
    metric = get_object_or_404(TechExecutionMasterMetric, id=metric_id, is_deleted=False)
    metric.is_deleted = True
    metric.updated_by = request.user
    metric.save(update_fields=["is_deleted", "updated_by", "updated_at"])
    return build_project_response("TECH-METRIC-003", data={"id": str(metric.id)})


# ─────────────────────────────────────────────────────────────────────────────
# REVIEW — UPDATE
# ─────────────────────────────────────────────────────────────────────────────
@api_view(['PUT'])
@permission_classes([IsAuthenticated])
def update_tech_execution_project_review(request, org_id, user_id, review_id):
    review = get_object_or_404(TechExecutionProjectReview, id=review_id, is_deleted=False)
    serializer = TechExecutionProjectReviewSerializer(
        review, data=request.data, partial=True,
        context={"request": request, "org_id": org_id}
    )
    serializer.is_valid(raise_exception=True)
    updated_review = serializer.save()

    reviewer_name = None
    if updated_review.reviewer:
        reviewer_name = f"{updated_review.reviewer.first_name} {updated_review.reviewer.last_name}".strip()

    return build_project_response(
        "TECH-REVIEW-002",
        data={
            "id": str(updated_review.id),
            "project_id": str(updated_review.project.id),
            "master_metric_id": str(updated_review.master_metric.id),
            "master_metric_name": updated_review.master_metric_name,
            "month": updated_review.month,
            "year": updated_review.year,
            "score": float(updated_review.score),
            "score_percentage": float(updated_review.score_percentage),
            "comments": updated_review.comments,
            "reviewer_name": reviewer_name,
        }
    )


# ─────────────────────────────────────────────────────────────────────────────
# REVIEW — DELETE
# ─────────────────────────────────────────────────────────────────────────────
@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_tech_execution_project_review(request, org_id, user_id, review_id):
    review = get_object_or_404(TechExecutionProjectReview, id=review_id, is_deleted=False)
    review.is_deleted = True
    review.updated_by = request.user
    review.save(update_fields=["is_deleted", "updated_by", "updated_at"])
    return build_project_response("TECH-REVIEW-003", data={"id": str(review.id)})


# ─────────────────────────────────────────────────────────────────────────────
# GET — Tech Execution for a Project
# ─────────────────────────────────────────────────────────────────────────────
# pulse_app/controller/get_tech_execution.py
"""
GET /org/<org_id>/projects/<project_id>/tech-execution?month=February&year=2026

New behavior:
  - Check ProjectReviewCycle for this project+month+year
  - If cycle EXISTS  → review rows exist → return master + review data (scores populated)
  - If cycle MISSING → new project, NOT yet started → return master data only
                       review block will be null for every metric
                       NO review rows are created here

Review rows are only created on the FIRST PUT (first edit click).
"""

from datetime import datetime

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pulse_app.model.project import Project
from pulse_app.model.tech_execution_master_category import TechExecutionMasterCategory
from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric
from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview
from pulse_app.model.project_review_cycle import ProjectReviewCycle
from pulse_app.model.project_reviewer import ProjectReviewer
from pulse_app.utils.review_cycle_validator import validate_review_period


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_tech_execution(request, org_id, project_id):
    now   = datetime.now()
    month = request.query_params.get("month", now.strftime("%B"))
    year  = int(request.query_params.get("year", now.year))

    project = Project.objects.filter(id=project_id, is_deleted=False).first()
    if not project:
        return Response({"success": False, "message": "Project not found."}, status=404)

    # Period validation (before start_date / future month check)
    invalid = validate_review_period(project, month, year)
    if invalid:
        return invalid

    # ── Check cycle — determines if review has been started ──────────────────
    cycle = ProjectReviewCycle.objects.filter(
        project=project,
        review_type="tech",
        month=month,
        year=year,
    ).first()

    review_started = cycle is not None   # True = rows exist, False = new project

    # ── Reviewer info ─────────────────────────────────────────────────────────
    reviewer_obj  = ProjectReviewer.objects.filter(
        project=project
    ).select_related("tech_execution").first()
    reviewer_user = reviewer_obj.tech_execution if reviewer_obj else None
    reviewer_data = {
        "id":   str(reviewer_user.id),
        "name": f"{reviewer_user.first_name} {reviewer_user.last_name}".strip(),
    } if reviewer_user else None

    # ── Pre-fetch existing reviews (only if cycle exists) ────────────────────
    review_map = {}
    if review_started:
        reviews = TechExecutionProjectReview.objects.filter(
            project=project, month=month, year=year
        ).select_related("weightage")
        review_map = {str(r.master_metric_id): r for r in reviews}

    # ── Build response ────────────────────────────────────────────────────────
    categories = TechExecutionMasterCategory.objects.filter(
        org_id=org_id, is_deleted=False
    )

    total_score = 0.0
    data        = []

    for category in categories:
        metrics = TechExecutionMasterMetric.objects.filter(
            category=category, is_deleted=False
        )
        metrics_data = []

        for metric in metrics:
            review = review_map.get(str(metric.id))

            if review:
                review_block = {
                    "id": str(review.id),
                    "weightage": {
                        "id":    str(review.weightage.id),
                        "value": review.weightage.value,
                        "label": review.weightage.label,
                    } if review.weightage else None,
                    "score":            float(review.score),
                    "score_percentage": float(review.score_percentage),
                    "comments":         review.comments,
                }
                total_score += float(review.score_percentage)
            else:
                # No review yet — new project
                review_block = None

            metrics_data.append({
                "id":                str(metric.id),
                "sub_category":      metric.sub_category,
                "metric_percentage": float(metric.metric_percentage),
                "weight_percentage": metric.weight_percentage,
                "scoring_criteria":  metric.scoring_criteria,
                "review":            review_block,
            })

        data.append({
            "id":      str(category.id),
            "name":    category.name,
            "metrics": metrics_data,
        })

    return Response({
        "success":        True,
        "org_id":         str(org_id),
        "project_id":     str(project_id),
        "project_name":   project.name,
        "month":          month,
        "year":           year,
        "review_started": review_started,
        "cycle_status":   cycle.status if cycle else None,
        "reviewer":       reviewer_data,
        "total_score_percentage": round(total_score, 2),
        "data":           data,
    })
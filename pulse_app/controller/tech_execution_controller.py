"""
Tech Execution controller: master CRUD, project review, and GET.
"""
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pulse_app.model.project import Project
from pulse_app.model.tech_execution_master_category import TechExecutionMasterCategory
from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric
from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview
from pulse_app.model.project_review_cycle import ProjectReviewCycle
from pulse_app.model.project_reviewer import ProjectReviewer
from pulse_app.model.tech_weightage import TechWeightage
from pulse_app.utils.project_response import build_project_response
from pulse_app.utils.review_cycle_validator import validate_review_period
from pulse_app.utils.trigger_review_initialization import ensure_review_initialized


def _calc_score(weightage_value, scoring_criteria, metric_percentage):
    if not scoring_criteria or scoring_criteria == 0:
        return Decimal("0.00")
    result = (Decimal(str(weightage_value)) / Decimal(str(scoring_criteria))) * Decimal(str(metric_percentage))
    return result.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _serialize(review):
    return {
        "id": str(review.id),
        "project_id": str(review.project_id),
        "master_metric_id": str(review.master_metric_id),
        "category": review.snapshot_category_name,
        "metric": review.snapshot_sub_category,
        "metric_percentage": float(review.snapshot_metric_percentage) if review.snapshot_metric_percentage else None,
        "scoring_criteria": review.snapshot_scoring_criteria,
        "month": review.month,
        "year": review.year,
        "weightage": {
            "id": str(review.weightage.id),
            "value": review.weightage.value,
            "label": review.weightage.label,
        } if review.weightage else None,
        "score": float(review.score),
        "score_percentage": float(review.score_percentage),
        "comments": review.comments,
    }


# ─── Category CRUD ───────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_tech_execution_master_category(request, org_id, user_id):
    name = request.data.get("name", "").strip()
    if not name:
        return build_project_response("TECH-CATEGORY-ERROR", errors={"message": "name is required."})
    duplicate = TechExecutionMasterCategory.objects.filter(org_id=org_id, name=name, is_deleted=False).first()
    if duplicate:
        return build_project_response("TECH-CATEGORY-DUPLICATE", errors={"message": f"Category '{name}' already exists.", "existing_id": str(duplicate.id)})
    try:
        with transaction.atomic():
            category = TechExecutionMasterCategory.objects.create(org_id=org_id, name=name, created_by=request.user, updated_by=request.user)
        return build_project_response("TECH-CATEGORY-001", data={"id": str(category.id), "name": category.name})
    except Exception as e:
        return build_project_response("TECH-CATEGORY-ERROR", errors=str(e))


@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_tech_execution_master_category(request, org_id, user_id, category_id):
    category = get_object_or_404(TechExecutionMasterCategory, id=category_id, is_deleted=False)
    old_name = category.name
    name = request.data.get("name", category.name).strip()
    if name != old_name:
        duplicate = TechExecutionMasterCategory.objects.filter(org_id=org_id, name=name, is_deleted=False).exclude(id=category_id).first()
        if duplicate:
            return build_project_response("TECH-CATEGORY-DUPLICATE", errors={"message": f"Category '{name}' already exists.", "existing_id": str(duplicate.id)})
    category.name = name
    category.updated_by = request.user
    category.save(update_fields=["name", "updated_by", "updated_at"])
    affected_snapshot_rows = TechExecutionProjectReview.objects.filter(snapshot_category_name=old_name).count()
    return build_project_response("TECH-CATEGORY-002", data={
        "id": str(category.id), "name": category.name,
        "snapshot_note": f"{affected_snapshot_rows} existing review row(s) still reference '{old_name}' in their snapshots." if affected_snapshot_rows > 0 else None,
    })


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_tech_execution_master_category(request, org_id, user_id, category_id):
    category = get_object_or_404(TechExecutionMasterCategory, id=category_id, is_deleted=False)
    with transaction.atomic():
        metrics_deleted = TechExecutionMasterMetric.objects.filter(category=category, is_deleted=False).update(is_deleted=True)
        category.is_deleted = True
        category.updated_by = request.user
        category.save(update_fields=["is_deleted", "updated_by", "updated_at"])
    return build_project_response("TECH-CATEGORY-003", data={"id": str(category.id), "metrics_deleted": metrics_deleted, "snapshot_note": "Existing review rows retain their snapshots."})


# ─── Metric CRUD ─────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_tech_execution_master_metric(request, org_id, user_id):
    category_id = request.data.get("category")
    sub_category = str(request.data.get("sub_category", "")).strip()
    metric_pct = request.data.get("metric_percentage")
    scoring_criteria = request.data.get("scoring_criteria", 5)
    weight_pct = request.data.get("weight_percentage")
    if not category_id:
        return build_project_response("TECH-METRIC-VALIDATION", errors={"message": "category is required."})
    if not sub_category:
        return build_project_response("TECH-METRIC-VALIDATION", errors={"message": "sub_category is required."})
    if metric_pct is None:
        return build_project_response("TECH-METRIC-VALIDATION", errors={"message": "metric_percentage is required."})
    category = get_object_or_404(TechExecutionMasterCategory, id=category_id, is_deleted=False)
    duplicate = TechExecutionMasterMetric.objects.filter(category=category, sub_category=sub_category, is_deleted=False).first()
    if duplicate:
        return build_project_response("TECH-METRIC-DUPLICATE", errors={"message": f"Metric '{sub_category}' already exists.", "existing_id": str(duplicate.id)})
    try:
        with transaction.atomic():
            metric = TechExecutionMasterMetric.objects.create(org_id=org_id, category=category, sub_category=sub_category, metric_percentage=metric_pct, scoring_criteria=scoring_criteria, weight_percentage=weight_pct, created_by=request.user, updated_by=request.user)
        return build_project_response("TECH-METRIC-001", data={"id": str(metric.id), "category_id": str(category.id), "sub_category": metric.sub_category, "metric_percentage": float(metric.metric_percentage), "scoring_criteria": metric.scoring_criteria, "weight_percentage": metric.weight_percentage})
    except Exception as e:
        return build_project_response("TECH-METRIC-ERROR", errors=str(e))


@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_tech_execution_master_metric(request, org_id, user_id, metric_id):
    metric = get_object_or_404(TechExecutionMasterMetric, id=metric_id, is_deleted=False)
    metric.sub_category = request.data.get("sub_category", metric.sub_category).strip()
    metric.metric_percentage = request.data.get("metric_percentage", metric.metric_percentage)
    metric.scoring_criteria = request.data.get("scoring_criteria", metric.scoring_criteria)
    metric.weight_percentage = request.data.get("weight_percentage", metric.weight_percentage)
    metric.updated_by = request.user
    metric.save(update_fields=["sub_category", "metric_percentage", "scoring_criteria", "weight_percentage", "updated_by", "updated_at"])
    return build_project_response("TECH-METRIC-002", data={"id": str(metric.id), "sub_category": metric.sub_category, "metric_percentage": float(metric.metric_percentage), "scoring_criteria": metric.scoring_criteria, "weight_percentage": metric.weight_percentage, "category_id": str(metric.category.id)})


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_tech_execution_master_metric(request, org_id, user_id, metric_id):
    metric = get_object_or_404(TechExecutionMasterMetric, id=metric_id, is_deleted=False)
    metric.is_deleted = True
    metric.updated_by = request.user
    metric.save(update_fields=["is_deleted", "updated_by", "updated_at"])
    return build_project_response("TECH-METRIC-003", data={"id": str(metric.id), "snapshot_note": "Existing review rows retain their snapshots."})


# ─── Review: delete, create/update, update by id ─────────────────────────────

@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_tech_execution_project_review(request, org_id, user_id, review_id):
    review = get_object_or_404(TechExecutionProjectReview, id=review_id, is_deleted=False)
    review.is_deleted = True
    review.updated_by = request.user
    review.save(update_fields=["is_deleted", "updated_by", "updated_at"])
    return build_project_response("TECH-REVIEW-003", data={"id": str(review.id)})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_or_update_tech_execution_review(request, org_id, user_id, project_id):
    master_metric_id = request.data.get("master_metric")
    weightage_id = request.data.get("weightage")
    month = request.data.get("month")
    year = request.data.get("year")
    comments = request.data.get("comments", "")
    if not all([master_metric_id, weightage_id, month, year]):
        return build_project_response("TECH-REVIEW-ERROR", errors={"message": "master_metric, weightage, month and year are required."})
    project = get_object_or_404(Project, id=project_id)
    master_metric = get_object_or_404(TechExecutionMasterMetric, id=master_metric_id, is_deleted=False)
    weightage = get_object_or_404(TechWeightage, id=weightage_id, org_id=org_id, is_deleted=False)
    ensure_review_initialized(project, org_id, "tech", month, int(year))
    existing = TechExecutionProjectReview.objects.filter(project=project, master_metric=master_metric, month=month, year=int(year)).first()
    scoring_criteria = existing.snapshot_scoring_criteria if existing and existing.snapshot_scoring_criteria else master_metric.scoring_criteria or 5
    metric_percentage = existing.snapshot_metric_percentage if existing and existing.snapshot_metric_percentage else master_metric.metric_percentage or Decimal("0")
    score_pct = _calc_score(weightage.value, scoring_criteria, metric_percentage)
    review, created = TechExecutionProjectReview.objects.update_or_create(project=project, master_metric=master_metric, month=month, year=int(year), defaults={"weightage": weightage, "score": weightage.value, "score_percentage": score_pct, "comments": comments, "reviewer": request.user, "updated_by": request.user})
    return build_project_response("TECH-REVIEW-001", data=_serialize(review))


@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_tech_execution_project_review(request, org_id, user_id, review_id):
    review = get_object_or_404(TechExecutionProjectReview, id=review_id, is_deleted=False)
    comments = request.data.get("comments", review.comments)
    update_fields = ["comments", "reviewer", "updated_by", "updated_at"]
    weightage_id = request.data.get("weightage")
    if weightage_id:
        weightage = get_object_or_404(TechWeightage, id=weightage_id, org_id=org_id, is_deleted=False)
        scoring_criteria = review.snapshot_scoring_criteria or 5
        metric_percentage = review.snapshot_metric_percentage or Decimal("0")
        score_pct = _calc_score(weightage.value, scoring_criteria, metric_percentage)
        review.weightage = weightage
        review.score = weightage.value
        review.score_percentage = score_pct
        update_fields += ["weightage", "score", "score_percentage"]
    review.comments = comments
    review.reviewer = request.user
    review.updated_by = request.user
    review.save(update_fields=list(set(update_fields)))
    return build_project_response("TECH-REVIEW-002", data=_serialize(review))


# ─── GET project tech execution ──────────────────────────────────────────────

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_tech_execution(request, org_id, project_id):
    now = datetime.now()
    month = request.query_params.get("month", now.strftime("%B"))
    year = int(request.query_params.get("year", now.year))
    project = Project.objects.filter(id=project_id, is_deleted=False).first()
    if not project:
        return Response({"success": False, "message": "Project not found."}, status=404)
    invalid = validate_review_period(project, month, year)
    if invalid:
        return invalid
    cycle = ProjectReviewCycle.objects.filter(project=project, review_type="tech", month=month, year=year).first()
    review_started = cycle is not None
    reviewer_obj = ProjectReviewer.objects.filter(project=project).select_related("tech_execution").first()
    reviewer_user = reviewer_obj.tech_execution if reviewer_obj else None
    reviewer_data = {"id": str(reviewer_user.id), "name": f"{reviewer_user.first_name} {reviewer_user.last_name}".strip()} if reviewer_user else None
    review_map = {}
    if review_started:
        reviews = TechExecutionProjectReview.objects.filter(project=project, month=month, year=year, is_deleted=False).select_related("weightage")
        review_map = {str(r.master_metric_id): r for r in reviews}
    categories = TechExecutionMasterCategory.objects.filter(org_id=org_id, is_deleted=False)
    total_score = 0.0
    data = []
    for category in categories:
        metrics = TechExecutionMasterMetric.objects.filter(category=category, is_deleted=False)
        metrics_data = []
        for metric in metrics:
            review = review_map.get(str(metric.id))
            if review:
                metric_entry = {"id": str(metric.id), "sub_category": review.snapshot_sub_category or metric.sub_category, "metric_percentage": float(review.snapshot_metric_percentage) if review.snapshot_metric_percentage is not None else float(metric.metric_percentage), "scoring_criteria": review.snapshot_scoring_criteria or metric.scoring_criteria, "category_name": review.snapshot_category_name or category.name, "review": {"id": str(review.id), "weightage": {"id": str(review.weightage.id), "value": review.weightage.value, "label": review.weightage.label} if review.weightage else None, "score": float(review.score), "score_percentage": float(review.score_percentage), "comments": review.comments}}
                total_score += float(review.score_percentage)
            else:
                metric_entry = {"id": str(metric.id), "sub_category": metric.sub_category, "metric_percentage": float(metric.metric_percentage), "scoring_criteria": metric.scoring_criteria, "category_name": category.name, "review": None}
            metrics_data.append(metric_entry)
        data.append({"id": str(category.id), "name": category.name, "metrics": metrics_data})
    return Response({"success": True, "org_id": str(org_id), "project_id": str(project_id), "project_name": project.name, "month": month, "year": year, "review_started": review_started, "cycle_status": cycle.status if cycle else None, "reviewer": reviewer_data, "total_score_percentage": round(total_score, 2), "data": data})

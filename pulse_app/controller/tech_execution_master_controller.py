# pulse_app/controller/tech_execution_master_controller.py
"""
CRUD for Tech Execution master tables:
  - TechExecutionMasterCategory
  - TechExecutionMasterMetric
  - TechExecutionProjectReview (soft-delete only)

SNAPSHOT AWARENESS:
  When a category or metric is updated/deleted, existing review rows are
  intentionally NOT changed — their snapshot_* fields preserve what was
  true when those reviews were created. This is by design.
  Only future reviews (new months) will use the updated master data.
"""

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import ValidationError

from pulse_app.model.tech_execution_master_category import TechExecutionMasterCategory
from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric
from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview
from pulse_app.utils.project_response import build_project_response


# ─────────────────────────────────────────────────────────────────────────────
# CATEGORY — CREATE
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_tech_execution_master_category(request, org_id, user_id):
    """
    POST /org/<org_id>/users/<user_id>/create-tech-execution-master-category
    Body: { "name": "Code Quality" }
    """
    name = request.data.get("name", "").strip()
    if not name:
        return build_project_response("TECH-CATEGORY-ERROR",
            errors={"message": "name is required."})

    duplicate = TechExecutionMasterCategory.objects.filter(
        org_id=org_id, name=name, is_deleted=False
    ).first()
    if duplicate:
        return build_project_response("TECH-CATEGORY-DUPLICATE", errors={
            "message":     f"Category '{name}' already exists.",
            "existing_id": str(duplicate.id),
        })

    try:
        with transaction.atomic():
            category = TechExecutionMasterCategory.objects.create(
                org_id=org_id, name=name,
                created_by=request.user, updated_by=request.user,
            )
        return build_project_response("TECH-CATEGORY-001",
            data={"id": str(category.id), "name": category.name})
    except Exception as e:
        return build_project_response("TECH-CATEGORY-ERROR", errors=str(e))


# ─────────────────────────────────────────────────────────────────────────────
# CATEGORY — UPDATE
# Snapshot note: existing review rows keep their snapshot_category_name intact.
# Only reviews created AFTER this update will use the new name.
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_tech_execution_master_category(request, org_id, user_id, category_id):
    """
    PUT /org/<org_id>/users/<user_id>/tech-execution-master-category/<category_id>
    Body: { "name": "Code Quality (Updated)" }
    """
    category = get_object_or_404(TechExecutionMasterCategory, id=category_id, is_deleted=False)
    old_name = category.name

    name = request.data.get("name", category.name).strip()

    # Duplicate check — skip if name unchanged
    if name != old_name:
        duplicate = TechExecutionMasterCategory.objects.filter(
            org_id=org_id, name=name, is_deleted=False
        ).exclude(id=category_id).first()
        if duplicate:
            return build_project_response("TECH-CATEGORY-DUPLICATE", errors={
                "message": f"Category '{name}' already exists.",
                "existing_id": str(duplicate.id),
            })

    category.name       = name
    category.updated_by = request.user
    category.save(update_fields=["name", "updated_by", "updated_at"])

    # Count how many review rows exist with the old snapshot name (informational only)
    affected_snapshot_rows = TechExecutionProjectReview.objects.filter(
        snapshot_category_name=old_name
    ).count()

    return build_project_response("TECH-CATEGORY-002", data={
        "id":   str(category.id),
        "name": category.name,
        "snapshot_note": (
            f"{affected_snapshot_rows} existing review row(s) still reference "
            f"'{old_name}' in their snapshots — this is expected and correct."
        ) if affected_snapshot_rows > 0 else None,
    })


# ─────────────────────────────────────────────────────────────────────────────
# CATEGORY — DELETE (soft)
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_tech_execution_master_category(request, org_id, user_id, category_id):
    """
    DELETE /org/<org_id>/users/<user_id>/tech-execution-master-category/<category_id>/delete
    Soft delete. Existing review rows with snapshots are unaffected.
    Child metrics are also soft-deleted.
    """
    category = get_object_or_404(TechExecutionMasterCategory, id=category_id, is_deleted=False)

    with transaction.atomic():
        # Soft delete all child metrics first
        metrics_deleted = TechExecutionMasterMetric.objects.filter(
            category=category, is_deleted=False
        ).update(is_deleted=True)

        category.is_deleted = True
        category.updated_by = request.user
        category.save(update_fields=["is_deleted", "updated_by", "updated_at"])

    return build_project_response("TECH-CATEGORY-003", data={
        "id":              str(category.id),
        "metrics_deleted": metrics_deleted,
        "snapshot_note":   "Existing review rows retain their snapshots and are unaffected.",
    })


# ─────────────────────────────────────────────────────────────────────────────
# METRIC — CREATE
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_tech_execution_master_metric(request, org_id, user_id):
    """
    POST /org/<org_id>/users/<user_id>/create-tech-execution-master-metric
    Body: {
        "category":          "<uuid>",
        "sub_category":      "Unit Test Coverage",
        "metric_percentage": 10,
        "scoring_criteria":  5,
        "weight_percentage": 10
    }
    """
    category_id      = request.data.get("category")
    sub_category     = str(request.data.get("sub_category", "")).strip()
    metric_pct       = request.data.get("metric_percentage")
    scoring_criteria = request.data.get("scoring_criteria", 5)
    weight_pct       = request.data.get("weight_percentage")

    if not category_id:
        return build_project_response("TECH-METRIC-VALIDATION",
            errors={"message": "category is required."})
    if not sub_category:
        return build_project_response("TECH-METRIC-VALIDATION",
            errors={"message": "sub_category is required."})
    if metric_pct is None:
        return build_project_response("TECH-METRIC-VALIDATION",
            errors={"message": "metric_percentage is required."})

    category = get_object_or_404(TechExecutionMasterCategory, id=category_id, is_deleted=False)

    duplicate = TechExecutionMasterMetric.objects.filter(
        category=category, sub_category=sub_category, is_deleted=False
    ).first()
    if duplicate:
        return build_project_response("TECH-METRIC-DUPLICATE", errors={
            "message":     f"Metric '{sub_category}' already exists under this category.",
            "existing_id": str(duplicate.id),
        })

    try:
        with transaction.atomic():
            metric = TechExecutionMasterMetric.objects.create(
                org_id=org_id,
                category=category,
                sub_category=sub_category,
                metric_percentage=metric_pct,
                scoring_criteria=scoring_criteria,
                weight_percentage=weight_pct,
                created_by=request.user,
                updated_by=request.user,
            )
        return build_project_response("TECH-METRIC-001", data={
            "id":                str(metric.id),
            "category_id":       str(category.id),
            "sub_category":      metric.sub_category,
            "metric_percentage": float(metric.metric_percentage),
            "scoring_criteria":  metric.scoring_criteria,
            "weight_percentage": metric.weight_percentage,
        })
    except Exception as e:
        return build_project_response("TECH-METRIC-ERROR", errors=str(e))


# ─────────────────────────────────────────────────────────────────────────────
# METRIC — UPDATE
# Snapshot note: existing review rows keep their old snapshot_metric_percentage
# and snapshot_scoring_criteria. The updated values only affect new reviews.
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_tech_execution_master_metric(request, org_id, user_id, metric_id):
    """
    PUT /org/<org_id>/users/<user_id>/tech-execution-master-metric/<metric_id>
    Body: { "sub_category": "...", "metric_percentage": 15, "scoring_criteria": 5 }
    """
    metric = get_object_or_404(TechExecutionMasterMetric, id=metric_id, is_deleted=False)

    old_sub_category     = metric.sub_category
    old_metric_pct       = metric.metric_percentage
    old_scoring_criteria = metric.scoring_criteria

    metric.sub_category     = request.data.get("sub_category",     metric.sub_category).strip()
    metric.metric_percentage= request.data.get("metric_percentage", metric.metric_percentage)
    metric.scoring_criteria = request.data.get("scoring_criteria",  metric.scoring_criteria)
    metric.weight_percentage= request.data.get("weight_percentage", metric.weight_percentage)
    metric.updated_by       = request.user
    metric.save(update_fields=[
        "sub_category", "metric_percentage", "scoring_criteria",
        "weight_percentage", "updated_by", "updated_at"
    ])

    affected_snapshot_rows = TechExecutionProjectReview.objects.filter(
        master_metric=metric
    ).count()

    return build_project_response("TECH-METRIC-002", data={
        "id":                str(metric.id),
        "sub_category":      metric.sub_category,
        "metric_percentage": float(metric.metric_percentage),
        "scoring_criteria":  metric.scoring_criteria,
        "weight_percentage": metric.weight_percentage,
        "category_id":       str(metric.category.id),
        "snapshot_note": (
            f"{affected_snapshot_rows} existing review row(s) retain their original "
            f"snapshot values (metric_percentage={old_metric_pct}, "
            f"scoring_criteria={old_scoring_criteria}, sub_category='{old_sub_category}'). "
            f"New reviews will use the updated values."
        ) if affected_snapshot_rows > 0 else None,
    })


# ─────────────────────────────────────────────────────────────────────────────
# METRIC — DELETE (soft)
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_tech_execution_master_metric(request, org_id, user_id, metric_id):
    """
    DELETE /org/<org_id>/users/<user_id>/tech-execution-master-metric/<metric_id>/delete
    Soft delete. Existing review rows with snapshots are unaffected.
    """
    metric = get_object_or_404(TechExecutionMasterMetric, id=metric_id, is_deleted=False)

    metric.is_deleted = True
    metric.updated_by = request.user
    metric.save(update_fields=["is_deleted", "updated_by", "updated_at"])

    return build_project_response("TECH-METRIC-003", data={
        "id":            str(metric.id),
        "snapshot_note": "Existing review rows retain their snapshots and are unaffected.",
    })


# ─────────────────────────────────────────────────────────────────────────────
# REVIEW — SOFT DELETE
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_tech_execution_project_review(request, org_id, user_id, review_id):
    """
    DELETE /org/<org_id>/users/<user_id>/tech-execution-project-review/<review_id>/delete
    """
    review = get_object_or_404(TechExecutionProjectReview, id=review_id, is_deleted=False)
    review.is_deleted = True
    review.updated_by = request.user
    review.save(update_fields=["is_deleted", "updated_by", "updated_at"])
    return build_project_response("TECH-REVIEW-003", data={"id": str(review.id)})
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


# pulse_app/controller/get_tech_execution.py
"""
GET /org/<org_id>/projects/<project_id>/tech-execution?month=February&year=2026

SNAPSHOT BEHAVIOUR:
  When review_started=True (cycle exists), the metric rows in the response
  use snapshot_* fields from TechExecutionProjectReview — NOT live master values.
  This means even if the org renames a category or changes metric_percentage,
  the historical review for that month shows what was true at the time.

  When review_started=False (no cycle yet), the response uses live master values
  because no rows exist yet. The snapshot will be captured when the first POST fires.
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

    invalid = validate_review_period(project, month, year)
    if invalid:
        return invalid

    # ── Is this month's review already started? ───────────────────────────────
    cycle = ProjectReviewCycle.objects.filter(
        project=project, review_type="tech", month=month, year=year
    ).first()
    review_started = cycle is not None

    # ── Reviewer ──────────────────────────────────────────────────────────────
    reviewer_obj  = ProjectReviewer.objects.filter(
        project=project
    ).select_related("tech_execution").first()
    reviewer_user = reviewer_obj.tech_execution if reviewer_obj else None
    reviewer_data = {
        "id":   str(reviewer_user.id),
        "name": f"{reviewer_user.first_name} {reviewer_user.last_name}".strip(),
    } if reviewer_user else None

    # ── Pre-fetch review rows if cycle exists ─────────────────────────────────
    # Key: master_metric_id → review row (contains snapshot fields)
    review_map = {}
    if review_started:
        reviews = TechExecutionProjectReview.objects.filter(
            project=project, month=month, year=year, is_deleted=False
        ).select_related("weightage")
        review_map = {str(r.master_metric_id): r for r in reviews}

    # ── Build response ────────────────────────────────────────────────────────
    categories   = TechExecutionMasterCategory.objects.filter(org_id=org_id, is_deleted=False)
    total_score  = 0.0
    data         = []

    for category in categories:
        metrics      = TechExecutionMasterMetric.objects.filter(category=category, is_deleted=False)
        metrics_data = []

        for metric in metrics:
            review = review_map.get(str(metric.id))

            if review:
                # ── SNAPSHOT: use values from when the review was created ─────
                # These stay correct even if master was renamed/deleted/changed
                metric_entry = {
                    "id":                str(metric.id),
                    "sub_category":      review.snapshot_sub_category      or metric.sub_category,
                    "metric_percentage": float(review.snapshot_metric_percentage) if review.snapshot_metric_percentage is not None else float(metric.metric_percentage),
                    "scoring_criteria":  review.snapshot_scoring_criteria   or metric.scoring_criteria,
                    "category_name":     review.snapshot_category_name      or category.name,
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
                # ── No review yet: use live master values ─────────────────────
                
                metric_entry = {
                    "id":                str(metric.id),
                    "sub_category":      metric.sub_category,
                    "metric_percentage": float(metric.metric_percentage),
                    "scoring_criteria":  metric.scoring_criteria,
                    "category_name":     category.name,
                    "review":            None,
                }

            metrics_data.append(metric_entry)

        data.append({
            "id":      str(category.id),
            "name":    category.name,
            "metrics": metrics_data,
        })

    return Response({
        "success":                True,
        "org_id":                 str(org_id),
        "project_id":             str(project_id),
        "project_name":           project.name,
        "month":                  month,
        "year":                   year,
        "review_started":         review_started,
        "cycle_status":           cycle.status if cycle else None,
        "reviewer":               reviewer_data,
        "total_score_percentage": round(total_score, 2),
        "data":                   data,
    })
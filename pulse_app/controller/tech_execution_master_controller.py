from django.db import transaction
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from pulse_app.serializers.tech_execution_master_category_serializer import (
    TechExecutionMasterCategorySerializer
)
from pulse_app.utils.project_response import build_project_response


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_tech_execution_master_category(request, org_id, user_id):

    serializer = TechExecutionMasterCategorySerializer(
        data=request.data,
        context={"request": request}
    )

    try:
        with transaction.atomic():

            serializer.is_valid(raise_exception=True)
            category = serializer.save()

            return build_project_response(
                "TECH-CATEGORY-001",
                data={
                    "id": str(category.id),
                    "name": category.name
                }
            )

    except Exception as e:
        return build_project_response(
            "TECH-CATEGORY-ERROR",
            errors=str(e)
        )
    
from pulse_app.serializers.tech_execution_master_metric_serializer import (
    TechExecutionMasterMetricSerializer
)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_tech_execution_master_metric(request, org_id, user_id):

    serializer = TechExecutionMasterMetricSerializer(
        data=request.data,
        context={"request": request}
    )

    try:
        with transaction.atomic():

            serializer.is_valid(raise_exception=True)
            metric = serializer.save()

            return build_project_response(
                "TECH-METRIC-001",
                data={
                    "id": str(metric.id),
                    "subCategory": metric.sub_category
                }
            )

    except Exception as e:
        return build_project_response(
            "TECH-METRIC-ERROR",
            errors=str(e)
        )

# Import the model
from pulse_app.model.tech_execution_master_category import TechExecutionMasterCategory
from pulse_app.serializers.tech_execution_master_category_serializer import TechExecutionMasterCategorySerializer
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

@api_view(['PUT'])
@permission_classes([IsAuthenticated])
def update_tech_execution_master_category(request, org_id, user_id, category_id):

    # Get the category object
    category = get_object_or_404(
        TechExecutionMasterCategory,
        id=category_id,
        is_deleted=False
    )

    # Serialize and update
    serializer = TechExecutionMasterCategorySerializer(
        category,
        data=request.data,
        partial=True,
        context={"request": request}
    )
    serializer.is_valid(raise_exception=True)
    serializer.save(updated_by=request.user)

    # Return proper response without relying on message codes
    return Response({
        "success": True,
        "code": "TECH-CATEGORY-002",
        "message": "Tech Execution Master Category updated successfully",
        "data": {"categoryId": str(category.id)}
    })
from datetime import datetime
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.shortcuts import get_object_or_404

from pulse_app.model.project import Project
from pulse_app.model.tech_execution_master_category import TechExecutionMasterCategory
from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview
from pulse_app.model.project_reviewer import ProjectReviewer
from pulse_app.utils.initialize_tech_execution_reviews import initialize_tech_execution_reviews


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_project_tech_execution(request, org_id, project_id):
    """
    GET /api/v1/org/<uuid:org_id>/projects/<uuid:project_id>/tech-execution
    Optional query param: ?month=January  (defaults to current month)

    - Auto-initializes review rows for this project + month
    - Reviewer sourced from ProjectReviewer.tech_execution
    - Returns all categories -> metrics -> reviews for the given month
    """
    project = get_object_or_404(Project, id=project_id, is_deleted=False)

    # ── Resolve month ─────────────────────────────────────────────────────────
    month = request.query_params.get("month", datetime.now().strftime("%B"))

    # ── Auto-initialize missing review rows for this project + month ──────────
    initialize_tech_execution_reviews(project, org_id, month)

    # ── Reviewer from ProjectReviewer.tech_execution ──────────────────────────
    project_reviewer = ProjectReviewer.objects.filter(
        project=project
    ).select_related("tech_execution").first()

    if project_reviewer and project_reviewer.tech_execution:
        reviewer = project_reviewer.tech_execution
        reviewer_data = {
            "id":   str(reviewer.id),
            "name": f"{reviewer.first_name} {reviewer.last_name}".strip()
        }
    else:
        reviewer_data = None

    # ── Categories + Metrics ──────────────────────────────────────────────────
    categories = TechExecutionMasterCategory.objects.filter(
        is_deleted=False,
        metrics__is_deleted=False
    ).distinct()

    data        = []
    total_score = 0.0

    for category in categories:
        category_dict = {
            "id":      str(category.id),
            "name":    category.name,
            "metrics": []
        }

        for metric in category.metrics.filter(is_deleted=False):
            review = TechExecutionProjectReview.objects.filter(
                project=project,
                master_metric=metric,
                month=month,
                is_deleted=False
            ).first()

            score = float(review.score) if review and review.score is not None else 0.0
            total_score += score

            category_dict["metrics"].append({
                "id":                str(metric.id),
                "sub_category":      metric.sub_category,
                "metric_percentage": float(metric.metric_percentage),
                "weight_percentage": metric.weight_percentage,
                "scoring_criteria":  metric.scoring_criteria,
                "review": {
                    "id":               str(review.id) if review else None,
                    "score":            score if review else None,
                    "score_percentage": float(review.score_percentage) if review else None,
                    "comments":         review.comments if review else None,
                }
            })

        data.append(category_dict)

    return Response({
        "success":      True,
        "org_id":       str(org_id),
        "project_id":   str(project.id),
        "project_name": project.name,
        "month":        month,
        "reviewer":     reviewer_data,
        "total_score":  round(total_score, 2),
        "data":         data
    })

# pulse_app/controller/tech_execution_master_controller.py

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric
from pulse_app.serializers.tech_execution_master_metric_serializer import TechExecutionMasterMetricSerializer

@api_view(['PUT'])
@permission_classes([IsAuthenticated])
def update_tech_execution_master_metric(request, org_id, user_id, metric_id):
    """
    Update a specific Tech Execution Metric (sub-category) by its ID.
    """

    # Get the metric object (ensure it is not deleted)
    metric = get_object_or_404(
        TechExecutionMasterMetric,
        id=metric_id,
        is_deleted=False
    )

    # Serialize and update
    serializer = TechExecutionMasterMetricSerializer(
        metric,
        data=request.data,
        partial=True,
        context={"request": request}
    )
    serializer.is_valid(raise_exception=True)
    serializer.save(updated_by=request.user)

    # Return response
    return Response({
        "success": True,
        "code": "TECH-METRIC-002",
        "message": "Tech Execution Metric updated successfully",
        "data": {
            "metric_id": str(metric.id),
            "sub_category": metric.sub_category,
            "metric_percentage": float(metric.metric_percentage),
            "weight_percentage": metric.weight_percentage,
            "scoring_criteria": metric.scoring_criteria,
            "category_id": str(metric.category.id)
        }
    })


# pulse_app/controller/tech_execution_project_controller.py

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview
from pulse_app.serializers.tech_execution_project_review_serializer import TechExecutionProjectReviewSerializer

@api_view(['PUT'])
@permission_classes([IsAuthenticated])
def update_tech_execution_project_review(request, org_id, user_id, review_id):
    """
    Update a specific Tech Execution Project Review by its ID
    """

    # Get the review object
    review = get_object_or_404(
        TechExecutionProjectReview,
        id=review_id,
        is_deleted=False
    )

    # Serialize and update (partial updates allowed)
    serializer = TechExecutionProjectReviewSerializer(
        review,
        data=request.data,
        partial=True,
        context={"request": request}
    )

    serializer.is_valid(raise_exception=True)
    updated_review = serializer.save(updated_by=request.user)

    # Get reviewer name safely
    if updated_review.reviewer:
        reviewer_name = f"{updated_review.reviewer.first_name} {updated_review.reviewer.last_name}"
    else:
        reviewer_name = None

    return Response({
        "success": True,
        "code": "TECH-REVIEW-002",
        "message": "Tech Execution Project Review updated successfully",
        "data": {
            "review_id": str(updated_review.id),
            "project_id": str(updated_review.project.id),
            "master_metric_id": str(updated_review.master_metric.id),
            "score": float(updated_review.score),
            "score_percentage": float(updated_review.score_percentage),
            "comments": updated_review.comments,
            "reviewer_name": reviewer_name
        }
    })

# pulse_app/controller/tech_execution_master_controller.py

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from pulse_app.model.tech_execution_master_category import TechExecutionMasterCategory

@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_tech_execution_master_category(request, org_id, user_id, category_id):
    """
    Soft delete a Tech Execution Master Category by ID
    """
    category = get_object_or_404(
        TechExecutionMasterCategory,
        id=category_id,
        is_deleted=False
    )

    category.is_deleted = True
    category.updated_by = request.user
    category.save()

    return Response({
        "success": True,
        "code": "TECH-CATEGORY-003",
        "message": "Tech Execution Master Category deleted successfully",
        "data": {"category_id": str(category.id)}
    })

from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric

@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_tech_execution_master_metric(request, org_id, user_id, metric_id):
    """
    Soft delete a Tech Execution Master Metric by ID
    """
    metric = get_object_or_404(
        TechExecutionMasterMetric,
        id=metric_id,
        is_deleted=False
    )

    metric.is_deleted = True
    metric.updated_by = request.user
    metric.save()

    return Response({
        "success": True,
        "code": "TECH-METRIC-003",
        "message": "Tech Execution Master Metric deleted successfully",
        "data": {"metric_id": str(metric.id)}
    })


from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview

@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_tech_execution_project_review(request, org_id, user_id, review_id):
    """
    Soft delete a Tech Execution Project Review by ID
    """
    review = get_object_or_404(
        TechExecutionProjectReview,
        id=review_id,
        is_deleted=False
    )

    review.is_deleted = True
    review.updated_by = request.user
    review.save()

    return Response({
        "success": True,
        "code": "TECH-REVIEW-003",
        "message": "Tech Execution Project Review deleted successfully",
        "data": {"review_id": str(review.id)}
    })

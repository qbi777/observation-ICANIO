"""
pulse_app/controller/project_controller.py

Thin HTTP layer for project management endpoints.
All errors raise AppException and are handled by custom_exception_handler.
Business/DB logic lives in service layer.
"""
import logging
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.model import Project
from pulse_app.model.project_execution_models import (
    ProjectExecutionCategory,
    ProjectExecutionOutcome,
    ProjectExecutionSubOutcome,
    ProjectExecutionReview,
)
from pulse_app.model.project_review_cycle import ProjectReviewCycle
from pulse_app.model.project_reviewer import ProjectReviewer
from pulse_app.model.project_consolidation import ProjectConsolidation
from pulse_app.model.user import User
from pulse_app.serializers.project_create_serializer import ProjectCreateSerializer
from pulse_app.serializers.project_detail_serializer import ProjectDetailSerializer
from pulse_app.serializers.project_update_serializer import ProjectUpdateSerializer
from pulse_app.serializers.project_request_serializers import ListProjectsHubRequestSerializer
from pulse_app.serializers.project_reviewer_serializer import ProjectReviewerSerializer
from pulse_app.serializers.project_consolidation_serializer import ProjectConsolidationSerializer
from pulse_app.service.project_service import get_projects_hub_service
from pulse_app.service.dropdown_service import (
    get_project_dropdown_service,
    get_org_project_dropdown_service,
)
from pulse_app.service.consolidation_service import upsert_consolidation
from pulse_app.service.resource_allocation_service import ResourceAllocationService
from pulse_app.utils.review_cycle_validator import validate_review_period
from pulse_app.utils.trigger_review_initialization import ensure_review_initialized
from pulse_app.utils.exception_handler import AppException, success_response, validation_error_response
from pulse_app.utils.project_response import build_project_response

logger = logging.getLogger(__name__)


# ── Project CRUD ──────────────────────────────────────────────────────────────

@extend_schema(
    summary="Create Project",
    description="Create a new project for an organisation/client.",
    request=ProjectCreateSerializer,
    tags=["Project"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_project(request, org_id, client_id, user_id):
    serializer = ProjectCreateSerializer(
        data=request.data,
        context={"request": request, "org_id": org_id, "client_id": client_id, "user_id": user_id},
    )
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("create_project org=%s client=%s user=%s", org_id, client_id, user_id)
    with transaction.atomic():
        project = serializer.save()
    return build_project_response("PROJECT-001", data={"projectId": str(project.id), "projectName": project.name})


@extend_schema(
    summary="Get Project Detail",
    description="Fetch full details of a specific project.",
    tags=["Project"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("project_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_detail(request, org_id, project_id):
    logger.info("get_project_detail project=%s org=%s", project_id, org_id)
    project = Project.objects.filter(id=project_id, organization_id=org_id, is_deleted=False).first()
    if not project:
        raise AppException("PROJECT-NOT-FOUND")
    serializer = ProjectDetailSerializer(project)
    return success_response("PROJECT-002", data=serializer.data)


@extend_schema(
    summary="Update Project",
    description="Update an existing project.",
    request=ProjectUpdateSerializer,
    tags=["Project"],
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project(request, org_id, client_id, user_id, project_id):
    project = Project.objects.select_related(
        "project_type", "project_status", "delivery_manager"
    ).prefetch_related(
        "resource_requirements__designation", "resource_requirements__currency"
    ).filter(id=project_id, organization_id=org_id, is_deleted=False).first()

    if not project:
        raise AppException("PROJECT-NOT-FOUND")

    serializer = ProjectUpdateSerializer(
        instance=project,
        data=request.data,
        context={"org_id": org_id, "client_id": client_id, "user_id": user_id},
    )
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("update_project project=%s org=%s", project_id, org_id)
    serializer.save()
    return success_response("PROJECT-003", data={"projectId": str(project.id)})


@extend_schema(
    summary="Delete Project",
    description="Soft-delete a project.",
    tags=["Project"],
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_project(request, org_id, client_id, user_id, project_id):
    project = Project.objects.filter(
        id=project_id, organization_id=org_id, client_id=client_id, is_deleted=False
    ).first()
    if not project:
        raise AppException("PROJECT-NOT-FOUND")

    logger.info("delete_project project=%s org=%s by user=%s", project_id, org_id, user_id)
    project.is_deleted = True
    project.updated_by_id = user_id
    project.save(update_fields=["is_deleted", "updated_by"])
    return success_response("PROJECT-004", data={"projectId": str(project.id)})


# ── Projects Hub & Dropdowns ──────────────────────────────────────────────────

@extend_schema(
    summary="Projects Hub",
    description="Paginated list of projects for an organisation with optional filters.",
    request=ListProjectsHubRequestSerializer,
    tags=["Project"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def get_projects_hub(request, org_id):
    serializer = ListProjectsHubRequestSerializer(data=request.data or {})
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    logger.info("get_projects_hub org=%s", org_id)
    result = get_projects_hub_service(serializer.validated_data, org_id)
    return success_response("PROJECT-002", data=result)


@extend_schema(
    summary="Project Dropdown (by Client)",
    description="Get project dropdown options for a specific client.",
    tags=["Dropdown"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_dropdown(request, org_id, client_id):
    logger.info("get_project_dropdown org=%s client=%s", org_id, client_id)
    data = get_project_dropdown_service(org_id, client_id)
    return success_response("PROJECT-002", data=data)


@extend_schema(
    summary="Organisation Projects Dropdown",
    description="Get all project dropdown options for an organisation.",
    tags=["Dropdown"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_org_project_dropdown(request, org_id):
    logger.info("get_org_project_dropdown org=%s", org_id)
    data = get_org_project_dropdown_service(org_id)
    return success_response("PROJECT-002", data=data)


# ── Project Reviewer ──────────────────────────────────────────────────────────

@extend_schema(
    summary="Add or Update Reviewer",
    description="Assign or update tech/project/devops reviewers for a project.",
    tags=["Project"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def add_or_update_reviewer(request, project_id):
    project = get_object_or_404(Project, id=project_id, is_deleted=False)
    data = request.data

    action_user = User.objects.filter(id=data.get("user_id")).first()
    if not action_user:
        raise AppException("USER-NOT-FOUND")

    tech_user = User.objects.filter(id=data.get("tech_execution_reviewer"), is_deleted=False).first()
    project_user = User.objects.filter(id=data.get("project_execution_reviewer"), is_deleted=False).first()
    devops_user = User.objects.filter(id=data.get("devops_reviewer"), is_deleted=False).first()

    if not all([tech_user, project_user, devops_user]):
        raise AppException("REVIEWER-NOT-FOUND")

    logger.info("add_or_update_reviewer project=%s", project_id)
    reviewer_obj, created = ProjectReviewer.objects.update_or_create(
        project=project,
        defaults={
            "tech_execution": tech_user,
            "project_execution": project_user,
            "devops": devops_user,
            "updated_by": action_user,
        },
    )
    if created:
        reviewer_obj.created_by = action_user
        reviewer_obj.save(update_fields=["created_by"])

    serializer = ProjectReviewerSerializer(reviewer_obj)
    msg_code = "REVIEWER-CREATED" if created else "REVIEWER-UPDATED"
    return success_response(msg_code, data=serializer.data)


@extend_schema(
    summary="Get Reviewer",
    description="Fetch reviewer details for the Add Reviewer page.",
    tags=["Project"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_add_reviewer(request, project_id):
    project = get_object_or_404(Project, id=project_id)
    logger.info("get_add_reviewer project=%s", project_id)
    try:
        reviewer = ProjectReviewer.objects.get(project=project)
        response_data = {
            "project_name": project.name,
            "due_date": project.end_date if project.end_date else "",
            "tech_execution_reviewer": reviewer.tech_execution.id if reviewer.tech_execution else "",
            "project_execution_reviewer": reviewer.project_execution.id if reviewer.project_execution else "",
            "devops_reviewer": reviewer.devops.id if reviewer.devops else "",
        }
    except ProjectReviewer.DoesNotExist:
        response_data = {
            "project_name": project.name,
            "due_date": project.end_date if project.end_date else "",
            "tech_execution_reviewer": "",
            "project_execution_reviewer": "",
            "devops_reviewer": "",
        }
    return success_response("PROJECT-002", data=response_data)


# ── Resource Allocation ───────────────────────────────────────────────────────

@extend_schema(
    summary="Get Resource Allocation Detail",
    description="Get overview of resource allocations for a project.",
    tags=["Project"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_resource_allocation_detail(request, org_id, project_id):
    logger.info("get_project_resource_allocation_detail project=%s org=%s", project_id, org_id)
    overview = ResourceAllocationService.get_project_allocation_overview(
        project_id=str(project_id), org_id=str(org_id)
    )
    if overview is None:
        raise AppException("PROJECT-NOT-FOUND")

    is_fixed = overview.pop("is_fixed", False)
    return success_response("PROJECT-002", data=[] if is_fixed else overview)


@extend_schema(
    summary="Save Resource Allocation",
    description="Bulk-save resource allocations for a project.",
    tags=["Project"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def save_resource_allocation(request, org_id, project_id, user_id):
    allocations = request.data.get("allocations")
    if not allocations or not isinstance(allocations, list) or len(allocations) == 0:
        raise AppException("RESOURCE-ALLOCATION-ERROR")

    for idx, item in enumerate(allocations):
        if not item.get("designation_id"):
            raise AppException("RESOURCE-ALLOCATION-ERROR")
        users = item.get("users")
        if not users or not isinstance(users, list) or len(users) == 0:
            raise AppException("RESOURCE-ALLOCATION-ERROR")
        for user_item in users:
            if not user_item.get("id"):
                raise AppException("RESOURCE-ALLOCATION-ERROR")
            allocated_dates = user_item.get("allocated_dates")
            if not allocated_dates or not isinstance(allocated_dates, list) or len(allocated_dates) == 0:
                raise AppException("RESOURCE-ALLOCATION-ERROR")
            for date_entry in allocated_dates:
                if not date_entry.get("start_date") or not date_entry.get("end_date"):
                    raise AppException("RESOURCE-ALLOCATION-ERROR")

    performed_by = User.objects.filter(id=str(user_id), is_active=True, is_deleted=False).first()
    logger.info("save_resource_allocation project=%s org=%s by user=%s", project_id, org_id, user_id)
    result = ResourceAllocationService.save_bulk_allocation(
        project_id=str(project_id), org_id=str(org_id),
        allocations=allocations, performed_by=performed_by,
    )
    return success_response("PROJECT-002", data=result)


@extend_schema(
    summary="Extend Resource Allocation",
    description="Extend existing resource allocations for a project.",
    tags=["Project"],
)
@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def extend_resource_allocation(request, org_id, project_id, user_id):
    extensions = request.data.get("extensions")
    if not extensions or not isinstance(extensions, list) or len(extensions) == 0:
        raise AppException("RESOURCE-ALLOCATION-ERROR")
    for item in extensions:
        if not item.get("assignment_id") or not item.get("start_date") or not item.get("end_date"):
            raise AppException("RESOURCE-ALLOCATION-ERROR")

    performed_by = User.objects.filter(id=str(user_id), is_active=True, is_deleted=False).first()
    logger.info("extend_resource_allocation project=%s org=%s by user=%s", project_id, org_id, user_id)
    result = ResourceAllocationService.extend_allocation(
        project_id=str(project_id), org_id=str(org_id),
        extensions=extensions, performed_by=performed_by,
    )
    return success_response("PROJECT-002", data=result)


# ── Consolidation ─────────────────────────────────────────────────────────────

@extend_schema(
    summary="Get Project Consolidation",
    description="Get project score consolidation for a given month.",
    tags=["Consolidation"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_consolidation(request, org_id, project_id):
    project = get_object_or_404(Project, id=project_id, is_deleted=False)
    month = request.query_params.get("month", datetime.now().strftime("%B"))
    logger.info("get_project_consolidation project=%s month=%s", project_id, month)
    consolidation = upsert_consolidation(project=project, org_id=org_id, month=month)
    serializer = ProjectConsolidationSerializer(consolidation)
    return success_response("PROJECT-002", data={
        "org_id": str(org_id),
        "project_id": str(project.id),
        "project_name": project.name,
        "month": month,
        "data": serializer.data,
    })


@extend_schema(
    summary="Get Org Consolidation",
    description="Get score consolidation for all projects in an organisation.",
    tags=["Consolidation"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_org_consolidation(request, org_id):
    month = request.query_params.get("month", datetime.now().strftime("%B"))
    logger.info("get_org_consolidation org=%s month=%s", org_id, month)
    projects = Project.objects.filter(organization_id=org_id, is_deleted=False)
    results = []
    for project in projects:
        consolidation = upsert_consolidation(project=project, org_id=org_id, month=month)
        serializer = ProjectConsolidationSerializer(consolidation)
        results.append({"project_id": str(project.id), "project_name": project.name, **serializer.data})
    return success_response("PROJECT-002", data={"org_id": str(org_id), "month": month, "data": results})


# ── Project Execution — GET ───────────────────────────────────────────────────

@extend_schema(
    summary="Get Project Execution",
    description="Fetch the project execution review tree with category/outcome/sub-outcome hierarchy.",
    tags=["Project Execution"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_execution(request, org_id, project_id):
    now = datetime.now()
    month = request.query_params.get("month", now.strftime("%B"))
    year = int(request.query_params.get("year", now.year))

    project = Project.objects.filter(id=project_id, is_deleted=False).first()
    if not project:
        raise AppException("PROJECT-NOT-FOUND")

    invalid = validate_review_period(project, month, year)
    if invalid:
        return invalid

    logger.info("get_project_execution project=%s month=%s year=%s", project_id, month, year)

    cycle = ProjectReviewCycle.objects.filter(
        project=project, review_type="project", month=month, year=year
    ).first()
    review_started = cycle is not None

    reviewer_obj = ProjectReviewer.objects.filter(project=project).select_related("project_execution").first()
    reviewer_user = reviewer_obj.project_execution if reviewer_obj else None
    reviewer_data = (
        {"id": str(reviewer_user.id), "name": f"{reviewer_user.first_name} {reviewer_user.last_name}".strip()}
        if reviewer_user else None
    )

    review_map = {}
    if review_started:
        for r in ProjectExecutionReview.objects.filter(project=project, month=month, year=year):
            key = f"{r.outcome_id}::{r.sub_outcome_id}"
            review_map[key] = r

    categories = ProjectExecutionCategory.objects.filter(org_id=org_id, is_deleted=False)
    total_weighted_score = 0.0
    data = []

    for category in categories:
        outcomes = ProjectExecutionOutcome.objects.filter(category=category, is_deleted=False)
        outcomes_data = []

        for outcome in outcomes:
            sub_outcomes = ProjectExecutionSubOutcome.objects.filter(outcome=outcome, is_deleted=False)

            def _review_block(review):
                if not review:
                    return None
                return {
                    "id": str(review.id),
                    "status": review.status,
                    "score": float(review.score),
                    "weighted_score": float(review.weighted_score),
                    "comments": review.comments,
                }

            if sub_outcomes.exists():
                subs_data = []
                for sub in sub_outcomes:
                    key = f"{outcome.id}::{sub.id}"
                    review = review_map.get(key)
                    if review and review.weighted_score:
                        total_weighted_score += float(review.weighted_score)
                    subs_data.append({
                        "id": str(sub.id),
                        "name": sub.name,
                        "weight_percentage": float(sub.weight_percentage),
                        "review": _review_block(review),
                    })
                outcomes_data.append({
                    "id": str(outcome.id),
                    "name": outcome.name,
                    "weight_percentage": float(outcome.weight_percentage),
                    "sub_outcomes": subs_data,
                    "review": None,
                })
            else:
                key = f"{outcome.id}::None"
                review = review_map.get(key)
                if review and review.weighted_score:
                    total_weighted_score += float(review.weighted_score)
                outcomes_data.append({
                    "id": str(outcome.id),
                    "name": outcome.name,
                    "weight_percentage": float(outcome.weight_percentage),
                    "sub_outcomes": [],
                    "review": _review_block(review),
                })

        data.append({
            "id": str(category.id),
            "name": category.name,
            "weight_percentage": float(category.weight_percentage),
            "outcomes": outcomes_data,
        })

    return success_response("PROJECT-002", data={
        "org_id": str(org_id),
        "project_id": str(project_id),
        "project_name": project.name,
        "month": month,
        "year": year,
        "review_started": review_started,
        "cycle_status": cycle.status if cycle else None,
        "reviewer": reviewer_data,
        "total_weighted_score": round(total_weighted_score, 2),
        "data": data,
    })


# ── Project Execution — Review ─────────────────────────────────────────────────

STATUS_CHOICES = ["yes", "no"]


def _calc_scores(status_val, weight_percentage):
    wp = Decimal(str(weight_percentage))
    if status_val == "yes":
        score = wp
        weighted_score = ((wp / Decimal("5")) * (wp / Decimal("100"))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    else:
        score = Decimal("0")
        weighted_score = Decimal("0")
    return score, weighted_score


def _serialize_review(review):
    return {
        "id": str(review.id),
        "category": review.snapshot_category_name,
        "outcome": review.snapshot_outcome_name,
        "sub_outcome": review.snapshot_sub_outcome_name,
        "weight_percentage": float(review.snapshot_weight_percentage) if review.snapshot_weight_percentage else None,
        "outcome_id": str(review.outcome_id),
        "sub_outcome_id": str(review.sub_outcome_id) if review.sub_outcome_id else None,
        "status": review.status,
        "score": float(review.score),
        "weighted_score": float(review.weighted_score),
        "comments": review.comments,
        "month": review.month,
        "year": review.year,
    }


@extend_schema(
    summary="Create / Update Project Execution Review",
    description="Submit or update a project execution review score for an outcome/sub-outcome.",
    tags=["Project Execution"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_or_update_project_execution_review(request, org_id, user_id, project_id):
    outcome_id = request.data.get("outcome")
    sub_outcome_id = request.data.get("sub_outcome")
    status_val = request.data.get("status")
    month = request.data.get("month")
    year = request.data.get("year")
    comments = request.data.get("comments", "")

    if not outcome_id or not status_val or status_val not in STATUS_CHOICES or not month or not year:
        raise AppException("PE-REVIEW-ERROR")

    project = get_object_or_404(Project, id=project_id)
    outcome = get_object_or_404(ProjectExecutionOutcome, id=outcome_id, is_deleted=False)
    sub_outcome = None
    if sub_outcome_id:
        sub_outcome = get_object_or_404(ProjectExecutionSubOutcome, id=sub_outcome_id, is_deleted=False)

    logger.info("create_or_update_project_execution_review project=%s outcome=%s month=%s", project_id, outcome_id, month)
    ensure_review_initialized(project, org_id, "project", month, int(year))

    existing = ProjectExecutionReview.objects.filter(
        project=project, outcome=outcome, sub_outcome=sub_outcome, month=month, year=int(year)
    ).first()
    weight_percentage = (
        existing.snapshot_weight_percentage
        if existing and existing.snapshot_weight_percentage is not None
        else (sub_outcome or outcome).weight_percentage
    )

    score, w_score = _calc_scores(status_val, weight_percentage)
    review, _ = ProjectExecutionReview.objects.update_or_create(
        project=project, outcome=outcome, sub_outcome=sub_outcome, month=month, year=int(year),
        defaults={
            "org_id": org_id, "category": outcome.category,
            "status": status_val, "score": score, "weighted_score": w_score,
            "comments": comments, "reviewer": request.user,
        },
    )
    return build_project_response("PE-REVIEW-001", data=_serialize_review(review))


@extend_schema(
    summary="Update Project Execution Review",
    description="Update an existing project execution review by review_id.",
    tags=["Project Execution"],
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project_execution_review(request, org_id, user_id, review_id):
    review = get_object_or_404(ProjectExecutionReview, id=review_id)
    status_val = request.data.get("status", review.status)
    comments = request.data.get("comments", review.comments)

    if status_val not in STATUS_CHOICES:
        raise AppException("PE-REVIEW-ERROR")

    weight_percentage = (
        review.snapshot_weight_percentage
        if review.snapshot_weight_percentage is not None
        else (review.sub_outcome or review.outcome).weight_percentage
    )
    score, w_score = _calc_scores(status_val, weight_percentage)

    logger.info("update_project_execution_review review=%s", review_id)
    review.status = status_val
    review.score = score
    review.weighted_score = w_score
    review.comments = comments
    review.reviewer = request.user
    review.save(update_fields=["status", "score", "weighted_score", "comments", "reviewer", "updated_at"])
    return build_project_response("PE-REVIEW-002", data=_serialize_review(review))


# ── Project Execution — Master CRUD ──────────────────────────────────────────

@extend_schema(
    summary="Create Project Execution Category",
    tags=["Project Execution"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_project_execution_category(request, org_id, user_id):
    name = request.data.get("name", "").strip()
    weight_percentage = request.data.get("weight_percentage")

    if not name or weight_percentage is None:
        raise AppException("PE-CATEGORY-ERROR")

    duplicate = ProjectExecutionCategory.objects.filter(org_id=org_id, name=name, is_deleted=False).first()
    if duplicate:
        raise AppException("PE-CATEGORY-DUPLICATE")

    logger.info("create_project_execution_category org=%s name=%s", org_id, name)
    with transaction.atomic():
        category = ProjectExecutionCategory.objects.create(
            org_id=org_id, name=name, weight_percentage=weight_percentage,
            created_by=request.user, updated_by=request.user,
        )
    return build_project_response("PE-CATEGORY-001", data={
        "id": str(category.id), "name": category.name,
        "weight_percentage": float(category.weight_percentage),
    })


@extend_schema(
    summary="Update Project Execution Category",
    tags=["Project Execution"],
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project_execution_category(request, org_id, user_id, category_id):
    category = get_object_or_404(ProjectExecutionCategory, id=category_id, is_deleted=False)
    old_name = category.name
    name = request.data.get("name", category.name).strip()
    weight_percentage = request.data.get("weight_percentage", category.weight_percentage)

    if name != old_name:
        dup = ProjectExecutionCategory.objects.filter(
            org_id=org_id, name=name, is_deleted=False
        ).exclude(id=category_id).first()
        if dup:
            raise AppException("PE-CATEGORY-DUPLICATE")

    logger.info("update_project_execution_category id=%s org=%s", category_id, org_id)
    category.name = name
    category.weight_percentage = weight_percentage
    category.updated_by = request.user
    category.save(update_fields=["name", "weight_percentage", "updated_by", "updated_at"])

    affected = ProjectExecutionReview.objects.filter(snapshot_category_name=old_name).count()
    return build_project_response("PE-CATEGORY-002", data={
        "id": str(category.id), "name": category.name,
        "weight_percentage": float(category.weight_percentage),
        "snapshot_note": (
            f"{affected} existing review row(s) still reference '{old_name}' in their snapshots — correct by design."
        ) if affected > 0 else None,
    })


@extend_schema(
    summary="Delete Project Execution Category",
    tags=["Project Execution"],
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_project_execution_category(request, org_id, user_id, category_id):
    category = get_object_or_404(ProjectExecutionCategory, id=category_id, is_deleted=False)
    logger.info("delete_project_execution_category id=%s", category_id)
    with transaction.atomic():
        outcome_ids = list(ProjectExecutionOutcome.objects.filter(category=category, is_deleted=False).values_list("id", flat=True))
        sub_deleted = ProjectExecutionSubOutcome.objects.filter(outcome_id__in=outcome_ids, is_deleted=False).update(is_deleted=True)
        outcomes_deleted = ProjectExecutionOutcome.objects.filter(category=category, is_deleted=False).update(is_deleted=True)
        category.is_deleted = True
        category.updated_by = request.user
        category.save(update_fields=["is_deleted", "updated_by", "updated_at"])
    return build_project_response("PE-CATEGORY-003", data={
        "id": str(category.id), "outcomes_deleted": outcomes_deleted,
        "sub_outcomes_deleted": sub_deleted,
        "snapshot_note": "Existing review rows retain their snapshots and are unaffected.",
    })


@extend_schema(
    summary="Create Project Execution Outcome",
    tags=["Project Execution"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_project_execution_outcome(request, org_id, user_id):
    category_id = request.data.get("category")
    name = request.data.get("name", "").strip()
    weight_percentage = request.data.get("weight_percentage")

    if not category_id or not name or weight_percentage is None:
        raise AppException("PE-OUTCOME-ERROR")

    category = get_object_or_404(ProjectExecutionCategory, id=category_id, is_deleted=False)
    dup = ProjectExecutionOutcome.objects.filter(category=category, name=name, is_deleted=False).first()
    if dup:
        raise AppException("PE-OUTCOME-DUPLICATE")

    logger.info("create_project_execution_outcome category=%s name=%s", category_id, name)
    with transaction.atomic():
        outcome = ProjectExecutionOutcome.objects.create(
            org_id=org_id, category=category, name=name, weight_percentage=weight_percentage,
            created_by=request.user, updated_by=request.user,
        )
    return build_project_response("PE-OUTCOME-001", data={
        "id": str(outcome.id), "category_id": str(category.id),
        "name": outcome.name, "weight_percentage": float(outcome.weight_percentage),
    })


@extend_schema(
    summary="Update Project Execution Outcome",
    tags=["Project Execution"],
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project_execution_outcome(request, org_id, user_id, outcome_id):
    outcome = get_object_or_404(ProjectExecutionOutcome, id=outcome_id, is_deleted=False)
    old_name = outcome.name
    old_weight = outcome.weight_percentage

    logger.info("update_project_execution_outcome id=%s", outcome_id)
    outcome.name = request.data.get("name", outcome.name).strip()
    outcome.weight_percentage = request.data.get("weight_percentage", outcome.weight_percentage)
    outcome.updated_by = request.user
    outcome.save(update_fields=["name", "weight_percentage", "updated_by", "updated_at"])

    affected = ProjectExecutionReview.objects.filter(snapshot_outcome_name=old_name).count()
    return build_project_response("PE-OUTCOME-002", data={
        "id": str(outcome.id), "category_id": str(outcome.category.id),
        "name": outcome.name, "weight_percentage": float(outcome.weight_percentage),
        "snapshot_note": (
            f"{affected} existing review row(s) still reference '{old_name}' (weight={old_weight}) — correct by design."
        ) if affected > 0 else None,
    })


@extend_schema(
    summary="Delete Project Execution Outcome",
    tags=["Project Execution"],
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_project_execution_outcome(request, org_id, user_id, outcome_id):
    outcome = get_object_or_404(ProjectExecutionOutcome, id=outcome_id, is_deleted=False)
    logger.info("delete_project_execution_outcome id=%s", outcome_id)
    with transaction.atomic():
        sub_deleted = ProjectExecutionSubOutcome.objects.filter(outcome=outcome, is_deleted=False).update(is_deleted=True)
        outcome.is_deleted = True
        outcome.updated_by = request.user
        outcome.save(update_fields=["is_deleted", "updated_by", "updated_at"])
    return build_project_response("PE-OUTCOME-003", data={
        "id": str(outcome.id), "sub_outcomes_deleted": sub_deleted,
        "snapshot_note": "Existing review rows retain their snapshots and are unaffected.",
    })


@extend_schema(
    summary="Create Project Execution Sub-Outcome",
    tags=["Project Execution"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_project_execution_sub_outcome(request, org_id, user_id):
    outcome_id = request.data.get("outcome")
    name = request.data.get("name", "").strip()
    weight_percentage = request.data.get("weight_percentage")

    if not outcome_id or not name or weight_percentage is None:
        raise AppException("PE-SUB-OUTCOME-ERROR")

    outcome = get_object_or_404(ProjectExecutionOutcome, id=outcome_id, is_deleted=False)
    dup = ProjectExecutionSubOutcome.objects.filter(outcome=outcome, name=name, is_deleted=False).first()
    if dup:
        raise AppException("PE-SUB-OUTCOME-DUPLICATE")

    logger.info("create_project_execution_sub_outcome outcome=%s name=%s", outcome_id, name)
    with transaction.atomic():
        sub = ProjectExecutionSubOutcome.objects.create(
            org_id=org_id, outcome=outcome, name=name, weight_percentage=weight_percentage,
            created_by=request.user, updated_by=request.user,
        )
    return build_project_response("PE-SUB-OUTCOME-001", data={
        "id": str(sub.id), "outcome_id": str(outcome.id),
        "name": sub.name, "weight_percentage": float(sub.weight_percentage),
    })


@extend_schema(
    summary="Update Project Execution Sub-Outcome",
    tags=["Project Execution"],
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_project_execution_sub_outcome(request, org_id, user_id, sub_outcome_id):
    sub = get_object_or_404(ProjectExecutionSubOutcome, id=sub_outcome_id, is_deleted=False)
    old_name = sub.name
    old_weight = sub.weight_percentage

    logger.info("update_project_execution_sub_outcome id=%s", sub_outcome_id)
    sub.name = request.data.get("name", sub.name).strip()
    sub.weight_percentage = request.data.get("weight_percentage", sub.weight_percentage)
    sub.updated_by = request.user
    sub.save(update_fields=["name", "weight_percentage", "updated_by", "updated_at"])

    affected = ProjectExecutionReview.objects.filter(snapshot_sub_outcome_name=old_name).count()
    return build_project_response("PE-SUB-OUTCOME-002", data={
        "id": str(sub.id), "outcome_id": str(sub.outcome.id),
        "name": sub.name, "weight_percentage": float(sub.weight_percentage),
        "snapshot_note": (
            f"{affected} existing review row(s) still reference '{old_name}' (weight={old_weight}) — correct by design."
        ) if affected > 0 else None,
    })


@extend_schema(
    summary="Delete Project Execution Sub-Outcome",
    tags=["Project Execution"],
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_project_execution_sub_outcome(request, org_id, user_id, sub_outcome_id):
    sub = get_object_or_404(ProjectExecutionSubOutcome, id=sub_outcome_id, is_deleted=False)
    logger.info("delete_project_execution_sub_outcome id=%s", sub_outcome_id)
    sub.is_deleted = True
    sub.updated_by = request.user
    sub.save(update_fields=["is_deleted", "updated_by", "updated_at"])
    return build_project_response("PE-SUB-OUTCOME-003", data={
        "id": str(sub.id),
        "snapshot_note": "Existing review rows retain their snapshots and are unaffected.",
    })
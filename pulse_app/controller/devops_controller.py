"""
pulse_app/controller/devops_controller.py

Thin HTTP layer for DevOps execution review and checklist management endpoints.
All errors raise AppException and are handled by custom_exception_handler.
"""
import logging
from datetime import datetime

from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from pulse_app.model.devops_models import Checklist, DevOpsReview, DevOpsAuditItemMaster
from pulse_app.model.organisation import Organisation
from pulse_app.model.project import Project
from pulse_app.model.project_review_cycle import ProjectReviewCycle
from pulse_app.model.project_reviewer import ProjectReviewer
from pulse_app.serializers.devops_serializer import DevOpsDropdownSerializer
from pulse_app.service.devops_service import get_devops_dropdown_users
from pulse_app.utils.exception_handler import AppException, success_response
from pulse_app.utils.project_response import build_project_response
from pulse_app.utils.review_cycle_validator import validate_review_period
from pulse_app.utils.trigger_review_initialization import ensure_review_initialized

logger = logging.getLogger(__name__)

STATUS_CHOICES = ["Yes", "No"]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _serialize(review):
    return {
        "id": str(review.id),
        "checklist_id": str(review.checklist_id),
        "checklist": review.snapshot_checklist_name,
        "max_score": review.snapshot_max_score,
        "audit_item": review.audit_item,
        "status": review.status,
        "actual_score": float(review.actual_score or 0),
        "comment": review.comment,
        "month": review.month,
        "year": review.year,
    }


def _get_org_id():
    org = Organisation.objects.filter(is_deleted=False).first()
    return org.id if org else None


# ── DevOps Dropdown ───────────────────────────────────────────────────────────

@extend_schema(
    summary="DevOps Reviewer Dropdown",
    description="Get users who can be assigned as DevOps reviewer.",
    tags=["DevOps"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def devops_dropdown(request, org_id):
    logger.info("devops_dropdown org=%s", org_id)
    devops_users = get_devops_dropdown_users(org_id)
    serializer = DevOpsDropdownSerializer(devops_users, many=True)
    return success_response("USER-DROPDOWN-001", data=serializer.data)


# ── Get DevOps Execution ──────────────────────────────────────────────────────

@extend_schema(
    summary="Get DevOps Execution",
    description="Get DevOps execution review tree with checklist/audit-item hierarchy for a project.",
    tags=["DevOps"],
    parameters=[
        OpenApiParameter("org_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("project_id", OpenApiTypes.UUID, location=OpenApiParameter.PATH),
        OpenApiParameter("month", OpenApiTypes.STR, location=OpenApiParameter.QUERY, description="e.g. February"),
        OpenApiParameter("year", OpenApiTypes.INT, location=OpenApiParameter.QUERY),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_devops_execution(request, org_id, project_id):
    now = datetime.now()
    month = request.query_params.get("month", now.strftime("%B"))
    year = int(request.query_params.get("year", now.year))

    project = Project.objects.filter(id=project_id, is_deleted=False).first()
    if not project:
        raise AppException("PROJECT-NOT-FOUND")

    invalid = validate_review_period(project, month, year)
    if invalid:
        return invalid

    logger.info("get_devops_execution project=%s month=%s year=%s", project_id, month, year)

    cycle = ProjectReviewCycle.objects.filter(
        project=project, review_type="devops", month=month, year=year
    ).first()
    review_started = cycle is not None

    reviewer_obj = ProjectReviewer.objects.filter(project=project).select_related("devops").first()
    reviewer_user = reviewer_obj.devops if reviewer_obj else None
    reviewer_data = (
        {"id": str(reviewer_user.id), "name": f"{reviewer_user.first_name} {reviewer_user.last_name}".strip()}
        if reviewer_user else None
    )

    review_map = {}
    if review_started:
        for r in DevOpsReview.objects.filter(project=project, month=month, year=year):
            review_map[(str(r.checklist_id), r.audit_item)] = r

    checklists = Checklist.objects.filter(org_id=org_id, is_deleted=False)
    total_actual_score = 0.0
    overall_max = 0.0
    data = []

    for checklist in checklists:
        if review_started:
            checklist_reviews = [r for r in review_map.values() if str(r.checklist_id) == str(checklist.id)]
            first = checklist_reviews[0] if checklist_reviews else None
            checklist_name = first.snapshot_checklist_name if first and first.snapshot_checklist_name else checklist.checklist
            max_score = first.snapshot_max_score if first and first.snapshot_max_score is not None else float(checklist.scores or 0)
            checklist_actual = sum(float(r.actual_score or 0) for r in checklist_reviews)
            score_pct = round((checklist_actual / max_score) * 100, 2) if max_score else 0.0
            total_actual_score += checklist_actual
            overall_max += max_score
            items_data = [
                {
                    "id": str(r.id), "audit_item": r.audit_item,
                    "status": r.status, "actual_score": float(r.actual_score or 0),
                    "max_score": max_score, "comment": r.comment,
                }
                for r in sorted(checklist_reviews, key=lambda x: str(x.created_at))
            ]
            data.append({
                "id": str(checklist.id), "checklist": checklist_name, "max_score": max_score,
                "total_actual_score": round(checklist_actual, 2),
                "score_percentage": score_pct, "audit_items": items_data,
            })
        else:
            master_items = DevOpsAuditItemMaster.objects.filter(
                checklist=checklist, is_deleted=False
            ).values_list("audit_item", flat=True)
            max_score = float(checklist.scores or 0)
            overall_max += max_score
            items_data = [
                {"id": None, "audit_item": ai, "status": None, "actual_score": None, "max_score": max_score, "comment": None}
                for ai in master_items
            ]
            data.append({
                "id": str(checklist.id), "checklist": checklist.checklist, "max_score": max_score,
                "total_actual_score": 0.0, "score_percentage": 0.0, "audit_items": items_data,
            })

    return success_response("PROJECT-002", data={
        "org_id": str(org_id), "project_id": str(project_id), "project_name": project.name,
        "month": month, "year": year, "review_started": review_started,
        "cycle_status": cycle.status if cycle else None, "reviewer": reviewer_data,
        "total_actual_score": round(total_actual_score, 2), "overall_max_score": overall_max,
        "overall_percentage": round((total_actual_score / overall_max) * 100, 2) if overall_max else 0.0,
        "data": data,
    })


# ── Create / Update DevOps Review ─────────────────────────────────────────────

@extend_schema(
    summary="Create or Update DevOps Review",
    description="Submit or update a DevOps execution review row for a checklist audit item.",
    tags=["DevOps"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_or_update_devops_execution_review(request, org_id, user_id, project_id):
    checklist_id = request.data.get("checklist")
    audit_item = request.data.get("audit_item", "").strip()
    status_val = request.data.get("status")
    month = request.data.get("month")
    year = request.data.get("year")
    comment = request.data.get("comment", "")

    if not checklist_id or not audit_item or not status_val or status_val not in STATUS_CHOICES or not month or not year:
        raise AppException("DEVOPS-REVIEW-ERROR")

    project = get_object_or_404(Project, id=project_id)
    checklist = get_object_or_404(Checklist, id=checklist_id, org_id=org_id, is_deleted=False)

    logger.info("create_or_update_devops_execution_review project=%s checklist=%s month=%s", project_id, checklist_id, month)
    ensure_review_initialized(project, org_id, "devops", month, int(year))

    existing = DevOpsReview.objects.filter(
        project=project, checklist=checklist, audit_item=audit_item, month=month, year=int(year)
    ).first()
    max_score = (
        existing.snapshot_max_score if existing and existing.snapshot_max_score is not None
        else float(checklist.scores or 0)
    )
    actual_score = max_score if status_val == "Yes" else 0.0

    review, _ = DevOpsReview.objects.update_or_create(
        project=project, checklist=checklist, audit_item=audit_item, month=month, year=int(year),
        defaults={
            "org_id": org_id, "status": status_val,
            "actual_score": actual_score, "comment": comment, "updated_by": request.user,
        }
    )
    return build_project_response("DEVOPS-REVIEW-001", data=_serialize(review))


# ── Update DevOps Review by ID ────────────────────────────────────────────────

@extend_schema(
    summary="Update DevOps Review",
    description="Update an existing DevOps execution review row by review_id.",
    tags=["DevOps"],
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_devops_execution_review(request, org_id, user_id, review_id):
    review = get_object_or_404(DevOpsReview, id=review_id)
    status_val = request.data.get("status", review.status)
    comment = request.data.get("comment", review.comment)

    if status_val not in STATUS_CHOICES:
        raise AppException("DEVOPS-REVIEW-ERROR")

    max_score = review.snapshot_max_score if review.snapshot_max_score is not None else float(review.checklist.scores or 0)
    actual_score = max_score if status_val == "Yes" else 0.0

    logger.info("update_devops_execution_review review=%s", review_id)
    review.status = status_val
    review.actual_score = actual_score
    review.comment = comment
    review.updated_by = request.user
    review.save(update_fields=["status", "actual_score", "comment", "updated_by", "updated_at"])
    return build_project_response("DEVOPS-REVIEW-002", data=_serialize(review))


# ── Delete DevOps Review ──────────────────────────────────────────────────────

@extend_schema(
    summary="Delete DevOps Review",
    description="Hard-delete a DevOps review row (no is_deleted field).",
    tags=["DevOps"],
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_devops_review(request, org_id, user_id, review_id):
    review = get_object_or_404(DevOpsReview, id=review_id)
    logger.info("delete_devops_review review=%s", review_id)
    review.delete()
    return build_project_response("DEVOPS-REVIEW-003", data={"id": str(review_id)})


# ── Checklist CRUD ────────────────────────────────────────────────────────────

@extend_schema(summary="Create DevOps Checklist", tags=["DevOps"])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_devops_checklist(request, org_id, user_id):
    name = request.data.get("checklist", "").strip()
    scores = request.data.get("scores", 10)

    if not name:
        raise AppException("DEVOPS-CHECKLIST-ERROR")

    dup = Checklist.objects.filter(org_id=org_id, checklist=name, is_deleted=False).first()
    if dup:
        raise AppException("DEVOPS-CHECKLIST-DUPLICATE")

    logger.info("create_devops_checklist org=%s name=%s", org_id, name)
    with transaction.atomic():
        checklist = Checklist.objects.create(
            org_id=org_id, checklist=name, scores=scores,
            created_by=request.user, updated_by=request.user,
        )
    return build_project_response("DEVOPS-CHECKLIST-001", data={
        "id": str(checklist.id), "checklist": checklist.checklist, "scores": checklist.scores,
    })


@extend_schema(summary="Update DevOps Checklist", tags=["DevOps"])
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_devops_checklist(request, org_id, user_id, checklist_id):
    checklist = get_object_or_404(Checklist, id=checklist_id, is_deleted=False)
    old_name = checklist.checklist
    old_scores = checklist.scores

    logger.info("update_devops_checklist id=%s org=%s", checklist_id, org_id)
    checklist.checklist = request.data.get("checklist", checklist.checklist).strip()
    checklist.scores = request.data.get("scores", checklist.scores)
    checklist.updated_by = request.user
    checklist.save(update_fields=["checklist", "scores", "updated_by", "updated_at"])

    affected = DevOpsReview.objects.filter(snapshot_checklist_name=old_name).count()
    return build_project_response("DEVOPS-CHECKLIST-002", data={
        "id": str(checklist.id), "checklist": checklist.checklist, "scores": checklist.scores,
        "snapshot_note": (
            f"{affected} existing review row(s) still reference '{old_name}' (max_score={old_scores}) — correct by design."
        ) if affected > 0 else None,
    })


@extend_schema(summary="Delete DevOps Checklist", tags=["DevOps"])
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_devops_checklist(request, org_id, user_id, checklist_id):
    checklist = get_object_or_404(Checklist, id=checklist_id, is_deleted=False)
    logger.info("delete_devops_checklist id=%s org=%s", checklist_id, org_id)
    with transaction.atomic():
        master_deleted = DevOpsAuditItemMaster.objects.filter(
            checklist=checklist, is_deleted=False
        ).update(is_deleted=True)
        checklist.is_deleted = True
        checklist.updated_by = request.user
        checklist.save(update_fields=["is_deleted", "updated_by", "updated_at"])

    review_count = DevOpsReview.objects.filter(checklist=checklist).count()
    return build_project_response("DEVOPS-CHECKLIST-003", data={
        "id": str(checklist.id), "audit_item_masters_deleted": master_deleted,
        "existing_review_rows_preserved": review_count,
        "snapshot_note": "Existing review rows are unaffected — they carry snapshot_checklist_name and snapshot_max_score.",
    })


# ── Admin: Migrate DevOps Audit Items ────────────────────────────────────────

@extend_schema(
    summary="Migrate DevOps Audit Items",
    description="One-time migration: copy distinct audit_items from DevOpsReview → DevOpsAuditItemMaster. Idempotent. Requires header X-Confirm-Delete: yes.",
    tags=["DevOps"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def migrate_devops_audit_items(request):
    if request.META.get("HTTP_X_CONFIRM_DELETE", "").strip().lower() != "yes":
        raise AppException("DEVOPS-MIGRATE-ERROR")

    org_id = _get_org_id()
    if not org_id:
        raise AppException("ORGANISATION_NOT_FOUND")

    logger.info("migrate_devops_audit_items started")
    existing_pairs = DevOpsReview.objects.values("checklist_id", "audit_item").distinct()
    created_count = 0
    skipped_count = 0

    for pair in existing_pairs:
        checklist_id = pair["checklist_id"]
        audit_item = pair["audit_item"]
        if not audit_item or not checklist_id:
            skipped_count += 1
            continue
        try:
            checklist = Checklist.objects.get(id=checklist_id)
        except Checklist.DoesNotExist:
            skipped_count += 1
            continue

        _, created = DevOpsAuditItemMaster.objects.get_or_create(
            checklist=checklist, audit_item=audit_item,
            defaults={"org_id": org_id, "is_deleted": False},
        )
        if created:
            created_count += 1
        else:
            skipped_count += 1

    DevOpsAuditItemMaster.objects.filter(org_id__isnull=True).update(org_id=org_id)
    total_master = DevOpsAuditItemMaster.objects.filter(is_deleted=False).count()

    logger.info("migrate_devops_audit_items done — created=%d skipped=%d total=%d", created_count, skipped_count, total_master)
    return success_response("PROJECT-002", data={
        "created": created_count, "already_existed": skipped_count, "total_in_master": total_master,
    })
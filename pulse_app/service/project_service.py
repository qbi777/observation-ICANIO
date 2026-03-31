"""
pulse_app/service/project_service.py

All project-related business logic and DB access.
Controllers only validate input and call these methods.
"""
import logging
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from math import ceil

from django.db.models import Q

from pulse_app.model import Project
from pulse_app.model.project_execution_models import (
    ProjectExecutionCategory,
    ProjectExecutionOutcome,
    ProjectExecutionSubOutcome,
    ProjectExecutionReview,
)
from pulse_app.model.project_review_cycle import ProjectReviewCycle
from pulse_app.model.project_reviewer import ProjectReviewer
from pulse_app.model.user import User
from pulse_app.serializers.project_hub_serializer import ProjectHubSerializer
from pulse_app.serializers.project_consolidation_serializer import ProjectConsolidationSerializer
from pulse_app.service.consolidation_service import upsert_consolidation
from pulse_app.utils.exception_handler import AppException
from pulse_app.utils.trigger_review_initialization import ensure_review_initialized
from pulse_app.constants.project import ProjectCodes, TechCodes, PECodes, DevOpsCodes
from pulse_app.constants.user_codes import UserCodes

from pulse_app.service.organisation_service import validate_org

from datetime import datetime
from pulse_app.model.project import Project
from pulse_app.service.consolidation_service import upsert_consolidation
from pulse_app.serializers.project_consolidation_serializer import ProjectConsolidationSerializer
from pulse_app.model import Project, ProjectResourceRequirement, BillingType

logger = logging.getLogger(__name__)

STATUS_CHOICES = ["yes", "no"]
# Map API field names → ORM field names
SORT_FIELD_MAP = {
    "project_name": "name",
    "client_name":  "client__name",
    "status_name":  "project_status__name",
    "created_at":   "created_at",
}

# ── Helpers ───────────────────────────────────────────────────────────────────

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
        "id":              str(review.id),
        "category":        review.snapshot_category_name,
        "outcome":         review.snapshot_outcome_name,
        "sub_outcome":     review.snapshot_sub_outcome_name,
        "weight_percentage": float(review.snapshot_weight_percentage) if review.snapshot_weight_percentage else None,
        "outcome_id":      str(review.outcome_id),
        "sub_outcome_id":  str(review.sub_outcome_id) if review.sub_outcome_id else None,
        "status":          review.status,
        "score":           float(review.score),
        "weighted_score":  float(review.weighted_score),
        "comments":        review.comments,
        "month":           review.month,
        "year":            review.year,
    }


# ── Project CRUD ──────────────────────────────────────────────────────────────

class ProjectService:

    @staticmethod
    def create_project(validated_data, org_id, client_id, user_id):

        resources = validated_data.pop("resources", [])

        # 🔹 CREATE PROJECT
        project = Project.objects.create(
            name=validated_data.get("project_name"),
            project_scope=validated_data.get("project_scope"),
            project_description=validated_data.get("description"),

            project_type_id=validated_data.get("project_type_id"),
            project_status_id=validated_data.get("status_id"),
            delivery_manager_id=validated_data.get("delivery_manager_id"),

            start_date=validated_data.get("start_date"),
            end_date=validated_data.get("end_date"),

            organization_id=org_id,
            client_id=client_id,
            created_by_id=user_id,
        )

        # 🔹 CREATE RESOURCES
        resource_objs = []

        for res in resources:

            # validate billing_type_id exists
            billing_type = BillingType.objects.filter(
                id=res["billing_type_id"],
                is_deleted=False
            ).first()

            if not billing_type:
                raise AppException("Invalid billing_type_id")

            resource_objs.append(
                ProjectResourceRequirement(
                    project=project,
                    designation_id=res["role_id"],
                    organisation_id=org_id,
                    count=res["count"],
                    amount=res["amount"],
                    currency_id=res["currency_id"],
                    is_billable=res["is_billable"],                
                    billing_type_id=res["billing_type_id"],
                    experience=res.get("experience"),
                    percentage=res.get("percentage"),
                    created_by_id=user_id
                )
            )

        ProjectResourceRequirement.objects.bulk_create(resource_objs)

        return project

    @staticmethod
    def get_project_detail(project_id, org_id):
        validate_org(org_id)
        """
        Fetch a single project. Returns the Project instance.
        Raises AppException if not found.
        """
        project = Project.objects.filter(
            id=project_id, organization_id=org_id, is_deleted=False
        ).first()
        if not project:
            raise AppException(ProjectCodes.NotFound.PROJECT_NOT_FOUND)
        return project

    @staticmethod
    def delete_project(project_id, org_id, client_id, user_id):
        validate_org(org_id)
        """
        Soft-delete a project. Returns the deleted Project instance.
        Raises AppException if not found.
        """
        project = Project.objects.filter(
            id=project_id, organization_id=org_id,
            client_id=client_id, is_deleted=False
        ).first()
        if not project:
            raise AppException(ProjectCodes.NotFound.PROJECT_NOT_FOUND)

        logger.info("delete_project project=%s org=%s by user=%s", project_id, org_id, user_id)
        project.is_deleted    = True
        project.updated_by_id = user_id
        project.save(update_fields=["is_deleted", "updated_by"])
        return project

    # ── Projects Hub ──────────────────────────────────────────────────────────

    @staticmethod
    def get_projects_hub(body, org_id):
        validate_org(org_id)

        page      = int(body.get("page", 1))
        page_size = int(body.get("page_size", 10))
        filters   = body.get("filter") or {}

        search      = filters.get("search")
        client_ids  = filters.get("client_ids")
        project_ids = filters.get("project_ids")
        status_ids  = filters.get("status_ids")

        sort_fields = body.get("sort_by")  # list of {field, order} or None

        queryset = Project.objects.select_related(
            "client", "project_status"
        ).filter(
            organization_id=org_id,
            is_deleted=False,
            is_active=True,
        )

        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) |
                Q(client__name__icontains=search)
            )

        if client_ids:
            queryset = queryset.filter(client_id__in=client_ids)

        if project_ids:
            queryset = queryset.filter(id__in=project_ids)

        if status_ids:
            queryset = queryset.filter(project_status_id__in=status_ids)

        # ── Sorting ──────────────────────────────────────────────
        

        order_terms = []

        if sort_fields:
            for entry in sort_fields:
                field     = entry.get("field", "created_at")
                order     = entry.get("order", "asc")
                orm_field = SORT_FIELD_MAP.get(field, "created_at")
                order_terms.append(f"-{orm_field}" if order == "desc" else orm_field)

        if not order_terms:
            order_terms = ["-created_at"]   # default when sort_by is null / empty

        queryset = queryset.order_by(*order_terms)
        # ─────────────────────────────────────────────────────────

        total_records = queryset.count()
        total_pages   = ceil(total_records / page_size) if page_size else 1

        start         = (page - 1) * page_size
        response_data = []

        for project in queryset[start:start + page_size]:
            technical, execution, devops, consolidated = ProjectHubSerializer.generate_scores()
            response_data.append({
                "project_id":    project.id,
                "project_name":  project.name,
                "client_id":     project.client.id   if project.client   else None,
                "client_name":   project.client.name if project.client   else None,
                "technical":     technical,
                "execution":     execution,
                "devops":        devops,
                "consolidated":  consolidated,
                "status_id":     project.project_status.id   if project.project_status else None,
                "status_name":   project.project_status.name if project.project_status else None,
            })

        return {
            "pagination": {
                "page":          page,
                "page_size":     page_size,
                "total_records": total_records,
                "total_pages":   total_pages,
            },
            "data": response_data,
        }

# ── Reviewer ──────────────────────────────────────────────────────────────────

class ReviewerService:

    @staticmethod
    def upsert_reviewer(project, data):
        """
        Create or update all three reviewer slots for a project.
        Returns (reviewer_obj, created).
        Raises AppException if any user is not found.
        """
        action_user  = User.objects.filter(id=data.get("user_id")).first()
        if not action_user:
            raise AppException(UserCodes.NotFound.USER_NOT_FOUND)

        tech_user    = User.objects.filter(id=data.get("tech_execution_reviewer"),    is_deleted=False).first()
        project_user = User.objects.filter(id=data.get("project_execution_reviewer"), is_deleted=False).first()
        devops_user  = User.objects.filter(id=data.get("devops_reviewer"),            is_deleted=False).first()

        if not all([tech_user, project_user, devops_user]):
            raise AppException(ProjectCodes.NotFound.REVIEWER_NOT_FOUND)

        logger.info("upsert_reviewer project=%s", project.id)
        reviewer_obj, created = ProjectReviewer.objects.update_or_create(
            project=project,
            defaults={
                "tech_execution":    tech_user,
                "project_execution": project_user,
                "devops":            devops_user,
                "updated_by":        action_user,
            },
        )
        if created:
            reviewer_obj.created_by = action_user
            reviewer_obj.save(update_fields=["created_by"])

        return reviewer_obj, created

    @staticmethod
    def get_reviewer_data(project):
        """
        Fetch reviewer data for a project.
        Returns dict with project info and reviewer IDs (empty strings if unset).
        """
        base = {
            "project_name":               project.name,
            "due_date":                   project.end_date or "",
            "tech_execution_reviewer":    "",
            "project_execution_reviewer": "",
            "devops_reviewer":            "",
        }
        try:
            reviewer = ProjectReviewer.objects.get(project=project)
            base["tech_execution_reviewer"]    = reviewer.tech_execution.id    if reviewer.tech_execution    else ""
            base["project_execution_reviewer"] = reviewer.project_execution.id if reviewer.project_execution else ""
            base["devops_reviewer"]            = reviewer.devops.id            if reviewer.devops            else ""
        except ProjectReviewer.DoesNotExist:
            pass
        return base


# ── Consolidation ─────────────────────────────────────────────────────────────


class ConsolidationService:

    @staticmethod
    def get_project_consolidation(project, org_id, month, year):
        """
        Returns consolidation response dict for a single project.
        year is passed through so upsert_consolidation can scope
        the review queries to the correct cycle.
        """
        consolidation = upsert_consolidation(
            project=project,
            org_id=org_id,
            month=month,
            year=year,
        )
        serializer = ProjectConsolidationSerializer(consolidation)
        return {
            "org_id":       str(org_id),
            "project_id":   str(project.id),
            "project_name": project.name,
            "month":        month,
            "year":         year,
            "data":         serializer.data,
        }

    @staticmethod
    def get_org_consolidation(org_id, month, year):
        """
        Returns consolidation response dict for all projects in an org.
        """
        projects = Project.objects.filter(organization_id=org_id, is_deleted=False)
        results  = []
        for project in projects:
            consolidation = upsert_consolidation(
                project=project,
                org_id=org_id,
                month=month,
                year=year,
            )
            serializer = ProjectConsolidationSerializer(consolidation)
            results.append({
                "project_id":   str(project.id),
                "project_name": project.name,
                **serializer.data,
            })
        return {"org_id": str(org_id), "month": month, "year": year, "data": results}




# ── Project Execution ─────────────────────────────────────────────────────────

class ProjectExecutionService:

    @staticmethod
    def get_execution_tree(project, org_id, month, year):
        validate_org(org_id)
        """
        Build the full category → outcome → sub-outcome review tree for a project.
        Returns dict ready for the response payload.
        Raises AppException via validate_review_period (caller must check return value).
        """
        cycle          = ProjectReviewCycle.objects.filter(
            project=project, review_type="project", month=month, year=year
        ).first()
        review_started = cycle is not None

        reviewer_obj  = ProjectReviewer.objects.filter(project=project).select_related("project_execution").first()
        reviewer_user = reviewer_obj.project_execution if reviewer_obj else None
        reviewer_data = (
            {
                "id":   str(reviewer_user.id),
                "name": f"{reviewer_user.first_name} {reviewer_user.last_name}".strip(),
            }
            if reviewer_user else None
        )

        review_map = {}
        if review_started:
            for r in ProjectExecutionReview.objects.filter(project=project, month=month, year=year):
                review_map[f"{r.outcome_id}::{r.sub_outcome_id}"] = r

        categories           = ProjectExecutionCategory.objects.filter(org_id=org_id, is_deleted=False)
        total_weighted_score = 0.0
        data                 = []

        for category in categories:
            outcomes      = ProjectExecutionOutcome.objects.filter(category=category, is_deleted=False)
            outcomes_data = []

            for outcome in outcomes:
                sub_outcomes = ProjectExecutionSubOutcome.objects.filter(outcome=outcome, is_deleted=False)

                def _review_block(review):
                    if not review:
                        return None
                    return {
                        "id":             str(review.id),
                        "status":         review.status,
                        "score":          float(review.score),
                        "weighted_score": float(review.weighted_score),
                        "comments":       review.comments,
                    }

                if sub_outcomes.exists():
                    subs_data = []
                    for sub in sub_outcomes:
                        key    = f"{outcome.id}::{sub.id}"
                        review = review_map.get(key)
                        if review and review.weighted_score:
                            total_weighted_score += float(review.weighted_score)
                        subs_data.append({
                            "id":                str(sub.id),
                            "name":              sub.name,
                            "weight_percentage": float(sub.weight_percentage),
                            "review":            _review_block(review),
                        })
                    outcomes_data.append({
                        "id":                str(outcome.id),
                        "name":              outcome.name,
                        "weight_percentage": float(outcome.weight_percentage),
                        "sub_outcomes":      subs_data,
                        "review":            None,
                    })
                else:
                    key    = f"{outcome.id}::None"
                    review = review_map.get(key)
                    if review and review.weighted_score:
                        total_weighted_score += float(review.weighted_score)
                    outcomes_data.append({
                        "id":                str(outcome.id),
                        "name":              outcome.name,
                        "weight_percentage": float(outcome.weight_percentage),
                        "sub_outcomes":      [],
                        "review":            _review_block(review),
                    })

            data.append({
                "id":                str(category.id),
                "name":              category.name,
                "weight_percentage": float(category.weight_percentage),
                "outcomes":          outcomes_data,
            })

        return {
            "org_id":               str(org_id),
            "project_id":           str(project.id),
            "project_name":         project.name,
            "month":                month,
            "year":                 year,
            "review_started":       review_started,
            "cycle_status":         cycle.status if cycle else None,
            "reviewer":             reviewer_data,
            "total_weighted_score": round(total_weighted_score, 2),
            "data":                 data,
        }

    @staticmethod
    def upsert_review(project, org_id, outcome, sub_outcome, status_val, month, year, comments, reviewer_user):
        validate_org(org_id)
        """
        Create or update a single PE review row.
        Returns the review dict.
        """
        ensure_review_initialized(project, org_id, "project", month, int(year))

        existing = ProjectExecutionReview.objects.filter(
            project=project, outcome=outcome,
            sub_outcome=sub_outcome, month=month, year=int(year),
        ).first()
        weight_percentage = (
            existing.snapshot_weight_percentage
            if existing and existing.snapshot_weight_percentage is not None
            else (sub_outcome or outcome).weight_percentage
        )

        score, w_score = _calc_scores(status_val, weight_percentage)
        review, _      = ProjectExecutionReview.objects.update_or_create(
            project=project, outcome=outcome,
            sub_outcome=sub_outcome, month=month, year=int(year),
            defaults={
                "org_id":         org_id,
                "category":       outcome.category,
                "status":         status_val,
                "score":          score,
                "weighted_score": w_score,
                "comments":       comments,
                "reviewer":       reviewer_user,
            },
        )
        logger.info("upsert_review project=%s outcome=%s month=%s", project.id, outcome.id, month)
        return _serialize_review(review)

    @staticmethod
    def update_review(review, status_val, comments, reviewer_user):
        """
        Update an existing PE review by instance.
        Returns the review dict.
        """
        weight_percentage = (
            review.snapshot_weight_percentage
            if review.snapshot_weight_percentage is not None
            else (review.sub_outcome or review.outcome).weight_percentage
        )
        score, w_score = _calc_scores(status_val, weight_percentage)

        review.status         = status_val
        review.score          = score
        review.weighted_score = w_score
        review.comments       = comments
        review.reviewer       = reviewer_user
        review.save(update_fields=["status", "score", "weighted_score", "comments", "reviewer", "updated_at"])
        logger.info("update_review review=%s", review.id)
        return _serialize_review(review)


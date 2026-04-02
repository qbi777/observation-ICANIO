"""
Client service: all client-related business logic and DB access.
Controllers only validate and call these methods; no request/Response here.
"""
import re
import logging
from math import ceil

from django.db.models import Avg, Q, Count, Value
from django.db.models.functions import Concat
from math import ceil
from pulse_app.model.project_consolidation import ProjectConsolidation
from pulse_app.model.project import Project
from pulse_app.model.client import Client
from pulse_app.model.user import User
from pulse_app.model.region import Region
from pulse_app.model.industry import Industry
from pulse_app.model.organisation import Organisation
from pulse_app.utils.exception_handler import AppException
from pulse_app.constants.client_codes import ClientCodes
from pulse_app.service.organisation_service import validate_org

logger = logging.getLogger(__name__)

def _normalize_name(text):
    """Remove spaces, special chars, lowercase for fuzzy name comparison."""
    return re.sub(r'[\s\-_.,&]', '', text).lower()

class ClientService:
    """Business logic for client CRUD and listing."""

    @staticmethod
    def create_client(validated_data, organisation_id):
        """
        Create a client from validated data. Resolves FKs (region, managed_by, created_by).
        Returns the created Client instance.
        """
        validate_org(organisation_id)
        region_id    = validated_data.pop("region", None)
        industry_id  = validated_data.pop("industry_id", None)
        managed_by_id = validated_data.pop("managed_by", None)
        user_id      = validated_data.pop("user_id", None)

        if region_id:
            region = Region.objects.filter(id=region_id).first()
            if not region:
                raise AppException(ClientCodes.Validation.REGION_NOT_FOUND)
            validated_data["region"] = region

        if industry_id:
            industry = Industry.objects.filter(id=industry_id).first()
            if not industry:
                raise AppException(ClientCodes.Validation.INDUSTRY_NOT_FOUND)
            validated_data["industry"] = industry

        if managed_by_id:
            managed_by = User.objects.filter(id=managed_by_id).first()
            if not managed_by:
                raise AppException(ClientCodes.Validation.USER_NOT_FOUND)
            validated_data["managed_by"] = managed_by

        if user_id:
            creator = User.objects.filter(id=user_id).first()
            if not creator:
                raise AppException(ClientCodes.Validation.USER_NOT_FOUND)
            validated_data["created_by"] = creator

        org = Organisation.objects.filter(id=organisation_id, is_deleted=False).first()
        if not org:
            raise AppException(ClientCodes.Validation.ORGANISATION_NOT_FOUND)
        validated_data["organization"] = org
        validated_data["is_active"] = True
        validated_data["is_deleted"] = False

        return Client.objects.create(**validated_data)



    @staticmethod
    def list_clients(org_id, filter_params, page_size, page_number):
        validate_org(org_id)

        search     = filter_params.get("search", "")
        client_id  = filter_params.get("client_id", "")
        region_id  = filter_params.get("region_id", "")
        managed_id = filter_params.get("managed_id", "")
        industry_id = filter_params.get("industry_id", "")
        sort_by = filter_params.get("sort_by", "created_at")
        sort_order = filter_params.get("sort_order", "desc")

        queryset = Client.objects.filter(
            organization_id=org_id,
            is_deleted=False,
            is_active=True,
        )

        if industry_id:
            queryset = queryset.filter(industry_id=industry_id)

        if search:
            search = search.strip()
            parts = [p for p in search.split() if p]
            search_filter = Q()
            for part in parts:
                search_filter &= Q(name__icontains=part)
            queryset = queryset.filter(search_filter)

        if client_id:
            queryset = queryset.filter(id=client_id)
        if region_id:
            queryset = queryset.filter(region_id=region_id)
        if managed_id:
            queryset = queryset.filter(managed_by_id=managed_id)

        queryset = queryset.annotate(
            project_count=Count("projects", distinct=True),
            manager_full_name=Concat(
                "managed_by__first_name",
                Value(" "),
                "managed_by__last_name",
            )
        )

        SORT_FIELD_MAP = {
            "name": "name",
            "region": "region__name",
            "managed_by": "manager_full_name",
            "project_count": "project_count",
            "created_at": "created_at",
            "industry": "industry__name",
        }
        order_field = SORT_FIELD_MAP.get(sort_by, "created_at")
        if sort_order == "desc":
            order_field = f"-{order_field}"

        queryset = queryset.order_by(order_field).distinct()
        total_records = queryset.count()
        total_page = ceil(total_records / page_size) if page_size else 1
        start  = (page_number - 1) * page_size
        page_queryset = list(queryset[start: start + page_size])

        # ── Calculate client score from ProjectConsolidation ─────────────────
        # For each client: get all projects → all consolidation rows for those
        # projects → average (tech + exec + devops) / 3 → round to 2 dp.
        # All done in TWO queries for the whole page (not N+1).

        client_ids  = [c.id for c in page_queryset]

        # Query 1: get all project_ids grouped by client for this page
        projects = (
            Project.objects
            .filter(client_id__in=client_ids, is_deleted=False)
            .values("id", "client_id")
        )
        # Build map: client_id → [project_ids]
        client_projects: dict[str, list] = {}
        for proj in projects:
            cid = str(proj["client_id"])
            client_projects.setdefault(cid, []).append(proj["id"])

        all_project_ids = [pid for pids in client_projects.values() for pid in pids]

        # Query 2: average scores per project across all months
        consolidation_avgs = (
            ProjectConsolidation.objects
            .filter(project_id__in=all_project_ids)
            .values("project_id")
            .annotate(
                avg_tech  = Avg("technical_score"),
                avg_exec  = Avg("execution_score"),
                avg_devops= Avg("devops_score"),
            )
        )
        # Build map: project_id → averaged scores
        proj_scores: dict[str, dict] = {
            str(row["project_id"]): {
                "tech":   float(row["avg_tech"]   or 0),
                "exec":   float(row["avg_exec"]   or 0),
                "devops": float(row["avg_devops"] or 0),
            }
            for row in consolidation_avgs
        }

        # Compute per-client score: average of all projects' 3-axis averages
        client_scores: dict[str, float] = {}
        for cid, pids in client_projects.items():
            scores = [proj_scores[str(pid)] for pid in pids if str(pid) in proj_scores]
            if scores:
                total = sum(
                    (s["tech"] + s["exec"] + s["devops"]) / 3
                    for s in scores
                )
                client_scores[cid] = round(total / len(scores), 2)
            else:
                client_scores[cid] = 0.0

        return {
            "queryset": page_queryset,
            "total_records": total_records,
            "total_page": total_page,
            "page_size": page_size,
            "page_number": page_number,
            "client_scores": client_scores,   
        }

    @staticmethod
    def get_client_detail(client_id):
        """
        Get a single client by id. Returns dict suitable for response.
        Raises AppException if not found.
        """
        client = (
            Client.objects.filter(id=client_id, is_deleted=False, is_active=True)
            .annotate(project_count=Count("projects"))
            .select_related("managed_by", "region","industry")
            .first()
        )
        if not client:
            raise AppException(ClientCodes.NotFound.CLIENT_NOT_FOUND)

        return {
            "id":   client.id,
            "name": client.name,
            "managed_by": (
                {
                    "id":   client.managed_by.id,
                    "name": f"{client.managed_by.first_name} {client.managed_by.last_name}",
                }
                if client.managed_by else None
            ),
            "region": (
                {"id": client.region.id, "name": client.region.name}
                if client.region else None
            ),
            "industry": (
                {"id": client.industry.id, "name": client.industry.name}
                if client.industry else None
            ),

            "locality":       client.locality,
            "contact_person": client.contact_person,
            "contact_email":  client.contact_email,
            "phone":          client.phone,
            "project_count":  client.project_count,
            "financial_score": 100,
        }

    @staticmethod
    def update_client(client_id, org_id, validated_data, updated_by_id):
        """
        Update a client. Returns updated Client instance.
        Raises AppException if not found.
        Resolves region and managed_by UUIDs to model instances.
        """
        validate_org(org_id)

        client = Client.objects.filter(
            id=client_id,
            organization_id=org_id,
            is_deleted=False,
            is_active=True,
        ).first()
        if not client:
            raise AppException(ClientCodes.NotFound.CLIENT_NOT_FOUND)

        data = dict(validated_data)
        update_fields = list(data.keys())

        if "region" in data and data["region"] is not None:
            region = Region.objects.filter(id=data.pop("region")).first()
            if region:
                client.region = region
                update_fields.append("region")

        if "managed_by" in data and data["managed_by"] is not None:
            user = User.objects.filter(id=data.pop("managed_by")).first()
            if user:
                client.managed_by = user
                update_fields.append("managed_by")
                
        if "industry" in data and data["industry"] is not None:
            industry = Industry.objects.filter(id=data.pop("industry")).first()
            if industry:
                client.industry = industry
                update_fields.append("industry")

        for attr, value in data.items():
            setattr(client, attr, value)

        client.updated_by_id = updated_by_id
        update_fields = list(dict.fromkeys(update_fields + ["updated_by_id", "updated_at"]))
        client.save(update_fields=update_fields)
        return client

    @staticmethod
    def delete_client(client_id, user_id):
        """
        Soft-delete a client. Returns True on success.
        Raises AppException if client or user not found.
        """
        try:
            client = Client.objects.get(id=client_id, is_deleted=False)
        except Client.DoesNotExist:
            raise AppException(ClientCodes.NotFound.CLIENT_NOT_FOUND)

        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            raise AppException(ClientCodes.Validation.USER_NOT_FOUND) # fixed: was UserCodes.Client.UserNotFound

        has_projects = client.projects.filter(is_deleted=False).exists()
        if has_projects:
            raise AppException(ClientCodes.Validation.CLIENT_HAS_PROJECTS)

        client.updated_by = user
        client.is_deleted = True
        client.save(update_fields=["updated_by", "is_deleted", "updated_at"])
        return True
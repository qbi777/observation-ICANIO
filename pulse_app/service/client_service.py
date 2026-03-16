"""
Client service: all client-related business logic and DB access.
Controllers only validate and call these methods; no request/Response here.
"""
import re
import logging
from math import ceil

from django.db.models import Q, Count

from pulse_app.model.client import Client
from pulse_app.model.user import User
from pulse_app.model.region import Region
from pulse_app.model.organisation import Organisation
from pulse_app.utils.exception_handler import AppException
from pulse_app.constants.client_codes import ClientCodes

logger = logging.getLogger(__name__)

from pulse_app.service.organisation_service import validate_org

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

        # ── Duplicate check ───────────────────────────────────
        name = validated_data.get("name", "").strip()
        contact_email = validated_data.get("contact_email", "").strip()
        phone = validated_data.get("phone", "").strip()
        normalized_name = _normalize_name(name)

        existing_clients = Client.objects.filter(
            organization_id=organisation_id,
            is_deleted=False,
        )
        duplicate = existing_clients.filter(
            Q(contact_email__iexact=contact_email) |
            Q(phone=phone)
        ).first()

        if not duplicate:
            for client in existing_clients:
                if _normalize_name(client.name) == normalized_name:
                    duplicate = client
                    break

            if duplicate:
                matched_by = []
                if _normalize_name(duplicate.name) == normalized_name:       matched_by.append("name")
                if duplicate.contact_email.lower() == contact_email.lower(): matched_by.append("email")
                if duplicate.phone == phone:                  matched_by.append("phone")

                logger.warning(
                    "Duplicate client attempt: org=%s name=%s email=%s phone=%s matched_by=%s existing_id=%s",
                    organisation_id, name, contact_email, phone, matched_by, duplicate.id
                )

            raise AppException(
                ClientCodes.Validation.DUPLICATE_CLIENT,
                data={
                    "matched_by": matched_by,
                    "existing_client": {
                        "id": str(duplicate.id),
                        "name": duplicate.name,
                        "contact_email": duplicate.contact_email,
                        "phone": duplicate.phone,
                        "contact_person": duplicate.contact_person,
                        "locality": duplicate.locality,
                    }
                }
            )
        region_id    = validated_data.pop("region", None)
        managed_by_id = validated_data.pop("managed_by", None)
        user_id      = validated_data.pop("user_id", None)

        if region_id:
            region = Region.objects.filter(id=region_id).first()
            if not region:
                raise AppException(ClientCodes.Validation.REGION_NOT_FOUND)
            validated_data["region"] = region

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
        """
        List clients with filters and pagination.
        Returns dict: queryset, total_records, total_page, page_size, page_number.
        """
        validate_org(org_id)
        search     = filter_params.get("search", "")
        client_id  = filter_params.get("client_id", "")
        region_id  = filter_params.get("region_id", "")
        managed_id = filter_params.get("managed_id", "")

        queryset = Client.objects.filter(
            organization_id=org_id,
            is_deleted=False,
            is_active=True,
        )

        if search:
            queryset = queryset.filter(
                Q(name__icontains=search)
                | Q(managed_by__first_name__icontains=search)
                | Q(managed_by__last_name__icontains=search)
                | Q(region__name__icontains=search)
            )
        if client_id:
            queryset = queryset.filter(id=client_id)
        if region_id:
            queryset = queryset.filter(region_id=region_id)
        if managed_id:
            queryset = queryset.filter(managed_by_id=managed_id)

        queryset      = queryset.distinct().annotate(project_count=Count("projects"))
        total_records = queryset.count()
        total_page    = ceil(total_records / page_size) if page_size else 1
        queryset      = queryset.order_by("-created_at")
        start         = (page_number - 1) * page_size
        page_queryset = queryset[start : start + page_size]

        return {
            "queryset":      page_queryset,
            "total_records": total_records,
            "total_page":    total_page,
            "page_size":     page_size,
            "page_number":   page_number,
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
            .select_related("managed_by", "region")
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
            raise AppException(ClientCodes.Validation.USER_NOT_FOUND)  # fixed: was UserCodes.Client.UserNotFound

        client.updated_by = user
        client.is_deleted = True
        client.save(update_fields=["updated_by", "is_deleted", "updated_at"])
        return True
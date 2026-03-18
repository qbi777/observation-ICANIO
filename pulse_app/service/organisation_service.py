# pulse_app/service/organisation_service.py

"""
Organisation Service — all business logic lives here.
The controller is a thin HTTP layer; nothing complex goes there.

ENDPOINTS SERVED:
  GET    /organisations            → list_organisations_service
  POST   /organisations            → create_organisation_service
  GET    /org/<org_id>             → get_organisation_service
  PUT    /org/<org_id>             → update_organisation_service
  DELETE /org/<org_id>             → delete_organisation_service

  (startup only)                  → get_or_create_default_org
  (other services)                → validate_org
"""

import logging
import os
from math import ceil

from django.db.models import Q
from django.core.validators import validate_email
from django.core.exceptions import ValidationError as DjangoValidationError

from pulse_app.model.organisation import Organisation
from pulse_app.model.region import Region
from pulse_app.constants.organisation_codes import OrgCodes
from pulse_app.serializers.organisation_serializer import OrganisationSerializer
from pulse_app.utils.exception_handler import AppException

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# PRIVATE — shared field validation
# ─────────────────────────────────────────────────────────────────────────────

def _validate_org_fields(name, contact_email, locality, region_id=None, exclude_id=None):
    """
    Validates all editable fields for an organisation.
    Raises AppException with errors dict if any field fails.
    """
    errors = {}

    # ── name ──────────────────────────────────────────────────────────────────
    if not name or not str(name).strip():
        errors["name"] = "Organisation name is required."
    elif len(str(name).strip()) > 200:
        errors["name"] = "Organisation name must be 200 characters or fewer."
    else:
<<<<<<< HEAD
        qs = Organisation.objects.filter(
            name__iexact=name.strip(),
            is_deleted=False
        )
=======
        query_set = Organisation.objects.filter(name__iexact=name.strip(), is_deleted=False)
>>>>>>> dev-merge
        if exclude_id:
            query_set = query_set.exclude(id=exclude_id)
        if query_set.exists():
            errors["name"] = f"An organisation named '{name.strip()}' already exists."

    # ── contact_email ─────────────────────────────────────────────────────────
    if not contact_email or not str(contact_email).strip():
        errors["contact_email"] = "Contact email is required."
    else:
        try:
            validate_email(str(contact_email).strip())
        except DjangoValidationError:
            errors["contact_email"] = "Enter a valid email address."
        else:
            query_set = Organisation.objects.filter(
                contact_email__iexact=contact_email.strip(),
                is_deleted=False,
            )
            if exclude_id:
                query_set = query_set.exclude(id=exclude_id)
            if query_set.exists():
                errors["contact_email"] = (
                    f"An organisation with email '{contact_email.strip()}' already exists."
                )

    # ── locality ──────────────────────────────────────────────────────────────
    if not locality or not str(locality).strip():
        errors["locality"] = "Locality (city / address) is required."
    elif len(str(locality).strip()) > 200:
        errors["locality"] = "Locality must be 200 characters or fewer."

    # ── region (optional) ─────────────────────────────────────────────────────
    if region_id:
        if not Region.objects.filter(id=region_id).exists():
            errors["region"] = f"Region with id '{region_id}' does not exist."

    # ── raise if any errors ───────────────────────────────────────────────────
    if errors:
        raise AppException(
            OrgCodes.Validation.ORG_VALIDATION_ERROR,
            data=errors
        )


# ─────────────────────────────────────────────────────────────────────────────
# STARTUP SEED — idempotent, called once at startup
# ─────────────────────────────────────────────────────────────────────────────

def get_or_create_default_org():
    """
    Reads DEFAULT_ORG_NAME / DEFAULT_ORG_REGION / DEFAULT_ORG_LOCALITY from .env
    and ensures exactly one matching Organisation row exists in the DB.
    Idempotent — safe to call multiple times.
    """
    name     = os.environ.get("DEFAULT_ORG_NAME",     "").strip()
    region   = os.environ.get("DEFAULT_ORG_REGION",   "").strip()
    locality = os.environ.get("DEFAULT_ORG_LOCALITY", "").strip()

    if not name:
        raise ValueError(
            "DEFAULT_ORG_NAME is not set in .env. Cannot seed default organisation."
        )
    if not locality:
        raise ValueError(
            "DEFAULT_ORG_LOCALITY is not set in .env. Cannot seed default organisation."
        )

    region_obj = None
    if region:
        region_obj = Region.objects.filter(name__iexact=region).first()
        if not region_obj:
            logger.warning(
                "get_or_create_default_org: region '%s' not found in DB. "
                "Organisation will be created without a region.", region
            )

    admin_email = os.environ.get("ADMIN_EMAIL", "admin@example.com").strip()

    org, created = Organisation.objects.get_or_create(
        name=       name,
        is_deleted= False,
        defaults={
            "contact_email": admin_email,
            "locality":      locality,
            "region":        region_obj,
            "is_active":     True,
        },
    )

    if created:
        logger.info("Default organisation '%s' created (id=%s).", name, org.id)
    else:
        logger.info("Default organisation '%s' already exists (id=%s). Skipped.", name, org.id)

    return org, created


# ─────────────────────────────────────────────────────────────────────────────
# VALIDATE ORG — shared helper used by other services
# ─────────────────────────────────────────────────────────────────────────────

def validate_org(org_id):
    """
    Validate that an organisation exists, is active, and is not deleted.
    Raises AppException if invalid.
    """
    org = Organisation.objects.filter(
        id=         org_id,
        is_deleted= False,
        is_active=  True,
    ).first()

    if not org:
        raise AppException(OrgCodes.NotFound.ORG_NOT_FOUND)

    return org


# ─────────────────────────────────────────────────────────────────────────────
# LIST
# ─────────────────────────────────────────────────────────────────────────────

def list_organisations_service(search="", page_number=1, page_size=10):
    """
    Paginated list of active organisations with optional search.
    Raises AppException on failure.
    Returns paginated dict.
    """
    query_set = (
        Organisation.objects
        .filter(is_deleted=False, is_active=True)
        .select_related("region")
        .order_by("-created_at")
    )

    if search:
        query_set = query_set.filter(
            Q(name__icontains=search)          |
            Q(contact_email__icontains=search) |
            Q(locality__icontains=search)
        )

    total_records = query_set.count()
    total_pages   = ceil(total_records / page_size) if page_size else 1

    start      = (page_number - 1) * page_size
    end        = start + page_size
    serializer = OrganisationSerializer(query_set[start:end], many=True)

    logger.info(
        "list_organisations_service | total=%s | page=%s | size=%s",
        total_records, page_number, page_size
    )

    return {
        "total_records": total_records,
        "page_number":   page_number,
        "page_size":     page_size,
        "total_pages":   total_pages,
        "data":          serializer.data,
    }


# ─────────────────────────────────────────────────────────────────────────────
# CREATE
# ─────────────────────────────────────────────────────────────────────────────

def create_organisation_service(data, created_by_user):
    """
    Create a new organisation.
    Raises AppException on validation or DB failure.
    Returns serialized org dict.
    """
    name          = str(data.get("name",          "")).strip()
    contact_email = str(data.get("contact_email", "")).strip()
    locality      = str(data.get("locality",      "")).strip()
    region_id     = data.get("region")
    is_active     = data.get("is_active", True)

    # raises AppException if invalid
    _validate_org_fields(name, contact_email, locality, region_id)

    region_obj = None
    if region_id:
        region_obj = Region.objects.filter(id=region_id).first()

    try:
        org = Organisation.objects.create(
            name=          name,
            contact_email= contact_email,
            locality=      locality,
            region=        region_obj,
            is_active=     is_active,
            created_by=    created_by_user,
            updated_by=    created_by_user,
        )
    except Exception as e:
        logger.exception("create_organisation_service DB error: %s", str(e))
        raise AppException(OrgCodes.Validation.ORG_UPDATE_FAILED)

    org.refresh_from_db()
    logger.info("Organisation created id=%s by user=%s", org.id, created_by_user.id)
    return OrganisationSerializer(org).data


# ─────────────────────────────────────────────────────────────────────────────
# GET SINGLE
# ─────────────────────────────────────────────────────────────────────────────

def get_organisation_service(org_id):
    """
    Fetch a single active non-deleted organisation by id.
    Raises AppException if not found.
    Returns serialized org dict.
    """
    org = (
        Organisation.objects
        .filter(id=org_id, is_deleted=False, is_active=True)
        .select_related("region")
        .first()
    )

    if not org:
        raise AppException(OrgCodes.NotFound.ORG_NOT_FOUND)

    logger.info("get_organisation_service | org_id=%s", org_id)
    return OrganisationSerializer(org).data


# ─────────────────────────────────────────────────────────────────────────────
# UPDATE
# ─────────────────────────────────────────────────────────────────────────────

def update_organisation_service(org_id, data, updated_by_user):
    """
    Validate and update an organisation's allowed fields.
    Partial update safe — any field not in data keeps its current stored value.
    Raises AppException on failure.
    Returns serialized org dict.
    """
    org = (
        Organisation.objects
        .filter(id=org_id, is_deleted=False, is_active=True)
        .select_related("region")
        .first()
    )

    if not org:
        raise AppException(OrgCodes.NotFound.ORG_NOT_FOUND)

    # Fall back to current stored values for any field not sent
    name          = data.get("name",          org.name)
    contact_email = data.get("contact_email", org.contact_email)
    locality      = data.get("locality",      org.locality)
    region_id     = data.get("region", str(org.region_id) if org.region_id else None)

    # raises AppException if invalid
    _validate_org_fields(
        name, contact_email, locality,
        region_id, exclude_id=org_id
    )

    update_fields = ["name", "contact_email", "locality", "updated_by", "updated_at"]

    org.name          = name.strip()
    org.contact_email = contact_email.strip()
    org.locality      = locality.strip()
    org.updated_by    = updated_by_user

    if "is_active" in data:
        org.is_active = data["is_active"]
        update_fields.append("is_active")

    if "region" in data:
        if region_id:
            org.region_id = region_id
        else:
            org.region = None
        update_fields.append("region")

    try:
        org.save(update_fields=list(set(update_fields)))
    except Exception as e:
        logger.exception("update_organisation_service DB error: %s", str(e))
        raise AppException(OrgCodes.Validation.ORG_UPDATE_FAILED)

    org.refresh_from_db()
    logger.info("Organisation updated id=%s by user=%s", org_id, updated_by_user.id)
    return OrganisationSerializer(org).data


# ─────────────────────────────────────────────────────────────────────────────
# DELETE
# ─────────────────────────────────────────────────────────────────────────────

def delete_organisation_service(org_id, deleted_by_user):
    """
    Soft-delete an organisation by setting is_deleted=True, is_active=False.
    Raises AppException if not found.
    Returns dict with deleted org id.
    """
    org = (
        Organisation.objects
        .filter(id=org_id, is_deleted=False, is_active=True)
        .first()
    )

    if not org:
        raise AppException(OrgCodes.NotFound.ORG_NOT_FOUND)

    org.is_deleted = True
    org.is_active  = False
    org.updated_by = deleted_by_user
    org.save(update_fields=["is_deleted", "is_active", "updated_by", "updated_at"])

    logger.info("Organisation deleted id=%s by user=%s", org_id, deleted_by_user.id)
    return {"id": str(org.id)}
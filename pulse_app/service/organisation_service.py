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


# ─────────────────────────────────────────────────────────────────────────────
# PRIVATE — shared field validation
# ─────────────────────────────────────────────────────────────────────────────

def _validate_org_fields(name, contact_email, locality, region_id=None, exclude_id=None):
    """
    Validates all editable fields for an organisation.

    Args:
        name          — org name (required)
        contact_email — email (required, valid, unique)
        locality      — city / address (required)
        region_id     — UUID of region row (optional)
        exclude_id    — UUID of org to skip during uniqueness checks (for update)

    Returns:
        (True,  None)         — all valid
        (False, errors_dict)  — one or more fields failed; dict is field → message
    """
    errors = {}

    # ── name ──────────────────────────────────────────────────────────────────
    if not name or not str(name).strip():
        errors["name"] = "Organisation name is required."
    elif len(str(name).strip()) > 200:
        errors["name"] = "Organisation name must be 200 characters or fewer."
    else:
        query_set = Organisation.objects.filter(name__iexact=name.strip(), is_deleted=False)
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

    if errors:
        return False, errors
    return True, None


# ─────────────────────────────────────────────────────────────────────────────
# STARTUP SEED — idempotent, called once at startup
# ─────────────────────────────────────────────────────────────────────────────

def get_or_create_default_org():
    """
    Reads DEFAULT_ORG_NAME / DEFAULT_ORG_REGION / DEFAULT_ORG_LOCALITY from .env
    and ensures exactly one matching Organisation row exists in the DB.
    Idempotent — safe to call multiple times.

    Returns:
        (org, created, code)

    Raises:
        ValueError if DEFAULT_ORG_NAME or DEFAULT_ORG_LOCALITY is missing from .env
    """
    name     = os.environ.get("DEFAULT_ORG_NAME",    "").strip()
    region   = os.environ.get("DEFAULT_ORG_REGION",  "").strip()
    locality = os.environ.get("DEFAULT_ORG_LOCALITY", "").strip()

    if not name:
        raise ValueError("DEFAULT_ORG_NAME is not set in .env. Cannot seed default organisation.")
    if not locality:
        raise ValueError("DEFAULT_ORG_LOCALITY is not set in .env. Cannot seed default organisation.")

    region_obj = None
    if region:
        region_obj = Region.objects.filter(name__iexact=region).first()
        if not region_obj:
            print(
                f"[WARN] get_or_create_default_org: region '{region}' not found in DB. "
                "Organisation will be created without a region."
            )

    admin_email = os.environ.get("ADMIN_EMAIL", "admin@example.com").strip()

    org, created = Organisation.objects.get_or_create(
        name=name,
        is_deleted=False,
        defaults={
            "contact_email": admin_email,
            "locality":      locality,
            "region":        region_obj,
            "is_active":     True,
        },
    )

    if created:
        print(f"[SEED] Default organisation '{name}' created (id={org.id}).")
    else:
        print(f"[SEED] Default organisation '{name}' already exists (id={org.id}). Skipped.")

    code = (
        OrgCodes.Success.ORG_SEEDED_SUCCESSFULLY
        if created
        else OrgCodes.Success.ORG_FETCHED_SUCCESSFULLY
    )
    return org, created, code


# ─────────────────────────────────────────────────────────────────────────────
# VALIDATE ORG — shared helper used by other services
# ─────────────────────────────────────────────────────────────────────────────

def validate_org(org_id):
    """
    Validate that an organisation exists, is active, and is not deleted.
    Raises AppException if invalid.
    Call this at the top of any service method that receives org_id.
    """
    org = Organisation.objects.filter(
        id=org_id,
        is_deleted=False,
        is_active=True,
    ).first()
    if not org:
        raise AppException(OrgCodes.NotFound.ORG_NOT_FOUND)
    return org


# ─────────────────────────────────────────────────────────────────────────────
# LIST
# ─────────────────────────────────────────────────────────────────────────────

def list_organisations_service(search="", page_number=1, page_size=10):
    """
    Paginated list of active organisations with optional name / email / locality search.

    Returns:
        {
          "total_records": int,
          "page_number":   int,
          "page_size":     int,
          "total_pages":   int,
          "data":          [serialized_org, ...]
        }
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

    Args:
        data            — validated_data dict from OrganisationCreateSerializer
        created_by_user — User instance (audit trail)

    Returns:
        (True,  serialized_dict,  OrgCodes.Success.ORG_CREATED_SUCCESSFULLY)
        (False, errors_dict,      OrgCodes.Validation.ORG_VALIDATION_ERROR)
        (False, error_str,        OrgCodes.Validation.ORG_UPDATE_FAILED)
    """
    name          = str(data.get("name",          "")).strip()
    contact_email = str(data.get("contact_email", "")).strip()
    locality      = str(data.get("locality",      "")).strip()
    region_id     = data.get("region")
    is_active     = data.get("is_active", True)

    valid, errors = _validate_org_fields(name, contact_email, locality, region_id)
    if not valid:
        return False, errors, OrgCodes.Validation.ORG_VALIDATION_ERROR

    region_obj = None
    if region_id:
        region_obj = Region.objects.filter(id=region_id).first()

    try:
        org = Organisation.objects.create(
            name          = name,
            contact_email = contact_email,
            locality      = locality,
            region        = region_obj,
            is_active     = is_active,
            created_by    = created_by_user,
            updated_by    = created_by_user,
        )
    except Exception as e:
        return False, str(e), OrgCodes.Validation.ORG_UPDATE_FAILED

    org.refresh_from_db()
    serializer = OrganisationSerializer(org)
    return True, serializer.data, OrgCodes.Success.ORG_CREATED_SUCCESSFULLY


# ─────────────────────────────────────────────────────────────────────────────
# GET SINGLE
# ─────────────────────────────────────────────────────────────────────────────

def get_organisation_service(org_id):
    """
    Fetch a single active non-deleted organisation by id.

    Returns:
        (True,  serialized_dict,  OrgCodes.Success.ORG_FETCHED_SUCCESSFULLY)
        (False, error_str,        OrgCodes.NotFound.ORG_NOT_FOUND)
    """
    org = (
        Organisation.objects
        .filter(id=org_id, is_deleted=False, is_active=True)
        .select_related("region")
        .first()
    )

    if not org:
        return False, "Organisation not found.", OrgCodes.NotFound.ORG_NOT_FOUND

    serializer = OrganisationSerializer(org)
    return True, serializer.data, OrgCodes.Success.ORG_FETCHED_SUCCESSFULLY


# ─────────────────────────────────────────────────────────────────────────────
# UPDATE
# ─────────────────────────────────────────────────────────────────────────────

def update_organisation_service(org_id, data, updated_by_user):
    """
    Validate and update an organisation's allowed fields.
    Partial update safe — any field not in `data` keeps its current stored value.

    Args:
        org_id          — UUID of org to update
        data            — validated_data dict from OrganisationUpdateSerializer
        updated_by_user — User instance (audit trail)

    Returns:
        (True,  serialized_dict,  OrgCodes.Success.ORG_UPDATED_SUCCESSFULLY)
        (False, error_str,        OrgCodes.NotFound.ORG_NOT_FOUND)
        (False, errors_dict,      OrgCodes.Validation.ORG_VALIDATION_ERROR)
        (False, error_str,        OrgCodes.Validation.ORG_UPDATE_FAILED)
    """
    org = (
        Organisation.objects
        .filter(id=org_id, is_deleted=False, is_active=True)
        .select_related("region")
        .first()
    )

    if not org:
        return False, "Organisation not found.", OrgCodes.NotFound.ORG_NOT_FOUND

    # Fall back to current stored values for any field not sent
    name          = data.get("name",          org.name)
    contact_email = data.get("contact_email", org.contact_email)
    locality      = data.get("locality",      org.locality)
    region_id     = data.get("region",        str(org.region_id) if org.region_id else None)

    valid, errors = _validate_org_fields(
        name, contact_email, locality, region_id, exclude_id=org_id
    )
    if not valid:
        return False, errors, OrgCodes.Validation.ORG_VALIDATION_ERROR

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
        return False, str(e), OrgCodes.Validation.ORG_UPDATE_FAILED

    org.refresh_from_db()
    serializer = OrganisationSerializer(org)
    return True, serializer.data, OrgCodes.Success.ORG_UPDATED_SUCCESSFULLY


# ─────────────────────────────────────────────────────────────────────────────
# DELETE
# ─────────────────────────────────────────────────────────────────────────────

def delete_organisation_service(org_id, deleted_by_user):
    """
    Soft-delete an organisation by setting is_deleted=True, is_active=False.

    Returns:
        (True,  {"id": str},  OrgCodes.Success.ORG_DELETED_SUCCESSFULLY)
        (False, error_str,    OrgCodes.NotFound.ORG_NOT_FOUND)
    """
    org = (
        Organisation.objects
        .filter(id=org_id, is_deleted=False, is_active=True)
        .first()
    )

    if not org:
        return False, "Organisation not found.", OrgCodes.NotFound.ORG_NOT_FOUND

    org.is_deleted = True
    org.is_active  = False
    org.updated_by = deleted_by_user
    org.save(update_fields=["is_deleted", "is_active", "updated_by", "updated_at"])

    return True, {"id": str(org.id)}, OrgCodes.Success.ORG_DELETED_SUCCESSFULLY
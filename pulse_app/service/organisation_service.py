from ..model.organisation import Organisation
from pulse_app.utils.exception_handler import AppException
# Claud -> generated

# pulse_app/service/organisation_service.py
"""
Organisation Service — all business logic lives here.
The controller is a thin HTTP layer; nothing complex goes there.

RESPONSIBILITIES:
  get_or_create_default_org()   reads .env, seeds default org at startup (idempotent)
  get_organisation_service()    fetch single org by id
  update_organisation_service() validate + update allowed fields
  list_organisations_service()  paginated list with optional search

ENV KEYS CONSUMED:
  DEFAULT_ORG_NAME      e.g.  ICANIO
  DEFAULT_ORG_REGION    e.g.  India       (matched to Region.name, case-insensitive)
  DEFAULT_ORG_LOCALITY  e.g.  Chennai
  ADMIN_EMAIL           used as contact_email when seeding the default org

VALIDATION RULES (enforced on every update):
  name          required, max 200 chars, unique across active orgs
  contact_email required, valid RFC email, unique across active orgs
  locality      required, max 200 chars
  region        optional — if given, must be an existing Region id
"""

import os

from django.core.validators import validate_email
from django.core.exceptions import ValidationError as DjangoValidationError

from pulse_app.model.organisation import Organisation
from pulse_app.model.region import Region
from pulse_app.constants.organisation_codes import OrgCodes


# ─────────────────────────────────────────────────────────────────────────────
# PRIVATE — serialiser
# ─────────────────────────────────────────────────────────────────────────────

def _serialize_org(org):
    """Consistent dict representation of a single Organisation row."""
    return {
        "id":            str(org.id),
        "name":          org.name,
        "contact_email": org.contact_email,
        "locality":      org.locality,
        "region": {
            "id":   str(org.region.id),
            "name": org.region.name,
        } if org.region else None,
        "is_active":  org.is_active,
        "created_at": org.created_at.isoformat() if org.created_at else None,
        "updated_at": org.updated_at.isoformat() if org.updated_at else None,
    }


# ─────────────────────────────────────────────────────────────────────────────
# PRIVATE — field validation
# ─────────────────────────────────────────────────────────────────────────────

def _validate_org_fields(name, contact_email, locality, region_id=None, exclude_id=None):
    """
    Validates all editable fields for an organisation.

    Args:
        name          — org name (required)
        contact_email — email (required, unique)
        locality      — city/address (required)
        region_id     — UUID string of region row (optional)
        exclude_id    — UUID of org to skip during uniqueness checks (for update)

    Returns:
        (True,  None)        — all valid
        (False, errors_dict) — one or more fields failed; dict is field → message
    """
    errors = {}

    # ── name ──────────────────────────────────────────────────────────────────
    if not name or not str(name).strip():
        errors["name"] = "Organisation name is required."
    elif len(str(name).strip()) > 200:
        errors["name"] = "Organisation name must be 200 characters or fewer."
    else:
        qs = Organisation.objects.filter(name__iexact=name.strip(), is_deleted=False)
        if exclude_id:
            qs = qs.exclude(id=exclude_id)
        if qs.exists():
            errors["name"] = f"An organisation named '{name.strip()}' already exists."

    # ── contact_email ──────────────────────────────────────────────────────────
    if not contact_email or not str(contact_email).strip():
        errors["contact_email"] = "Contact email is required."
    else:
        try:
            validate_email(str(contact_email).strip())
        except DjangoValidationError:
            errors["contact_email"] = "Enter a valid email address."
        else:
            qs = Organisation.objects.filter(
                contact_email__iexact=contact_email.strip(),
                is_deleted=False,
            )
            if exclude_id:
                qs = qs.exclude(id=exclude_id)
            if qs.exists():
                errors["contact_email"] = (
                    f"An organisation with email '{contact_email.strip()}' already exists."
                )

    # ── locality ───────────────────────────────────────────────────────────────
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
# ENV SEED — idempotent, called once at startup
# ─────────────────────────────────────────────────────────────────────────────

def get_or_create_default_org():
    """
    Reads DEFAULT_ORG_NAME / DEFAULT_ORG_REGION / DEFAULT_ORG_LOCALITY from .env
    and ensures exactly one matching Organisation row exists in the DB.

    Idempotent — safe to call multiple times:
      Org name already exists  →  return it, do nothing
      Org does not exist       →  create it

    Returns:
        (org, created, code)
          org     — Organisation instance
          created — True if a new row was inserted, False if already existed
          code    — OrgCodes.Success.ORG_SEEDED_SUCCESSFULLY (created) or OrgCodes.ORG_FETCHED (existed)

    Raises:
        ValueError if DEFAULT_ORG_NAME or DEFAULT_ORG_LOCALITY is missing from .env
    """
    name     = os.environ.get("DEFAULT_ORG_NAME",     "").strip()
    region   = os.environ.get("DEFAULT_ORG_REGION",   "").strip()
    locality = os.environ.get("DEFAULT_ORG_LOCALITY",  "").strip()

    if not name:
        raise ValueError(
            "DEFAULT_ORG_NAME is not set in .env. Cannot seed default organisation."
        )
    if not locality:
        raise ValueError(
            "DEFAULT_ORG_LOCALITY is not set in .env. Cannot seed default organisation."
        )

    # Resolve region by name — optional, won't crash if region row missing
    region_obj = None
    if region:
        region_obj = Region.objects.filter(name__iexact=region).first()
        if not region_obj:
            print(
                f"[WARN] get_or_create_default_org: region '{region}' not found in DB. "
                f"Organisation will be created without a region."
            )

    # Use ADMIN_EMAIL as the org contact email (safe default)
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

    code = OrgCodes.Success.ORG_SEEDED_SUCCESSFULLY if created else OrgCodes.ORG_FETCHED
    return org, created, code


# ─────────────────────────────────────────────────────────────────────────────
# GET SINGLE ORG
# ─────────────────────────────────────────────────────────────────────────────

def get_organisation_service(org_id):
    """
    Fetch a single active non-deleted organisation by id.

    Returns:
        (True,  serialized_dict,  OrgCodes.Success.ORG_FETCHED_SUCCESSFULLY)   — found
        (False, error_str,        OrgCodes.NotFound.ORG_NOT_FOUND)  — not found
    """
    org = (
        Organisation.objects
        .filter(id=org_id, is_deleted=False, is_active=True)
        .select_related("region")
        .first()
    )

    if not org:
        return False, "Organisation not found.", OrgCodes.NotFound.ORG_NOT_FOUND

    return True, _serialize_org(org), OrgCodes.ORG_FETCHED


# ─────────────────────────────────────────────────────────────────────────────
# UPDATE ORG
# ─────────────────────────────────────────────────────────────────────────────

def update_organisation_service(org_id, data, updated_by_user):
    """
    Validate and update an organisation's allowed fields.
    Partial update safe — any field not in `data` keeps its current value.

    Args:
        org_id          — UUID of org to update
        data            — dict with any of: name, contact_email, locality, region
        updated_by_user — User instance (audit trail)

    Returns:
        (True,  serialized_dict,  OrgCodes.Success.ORG_UPDATED_SUCCESSFULLY)    — updated
        (False, error_str,        OrgCodes.NotFound.ORG_NOT_FOUND)   — not found
        (False, errors_dict,      OrgCodes.Validation.ORG_VALIDATION_ERROR)  — validation failed
        (False, error_str,        OrgCodes.Validation.ORG_UPDATE_FAILED) — unexpected error
    """
    org = (
        Organisation.objects
        .filter(id=org_id, is_deleted=False, is_active=True)
        .select_related("region")
        .first()
    )

    if not org:
        return False, "Organisation not found.", OrgCodes.NotFound.ORG_NOT_FOUND

    # Build values — fall back to current stored value for any field not sent
    name          = data.get("name",          org.name)
    contact_email = data.get("contact_email", org.contact_email)
    locality      = data.get("locality",      org.locality)
    region_id     = data.get("region",        str(org.region_id) if org.region_id else None)

    # Validate (exclude self from uniqueness checks)
    valid, errors = _validate_org_fields(
        name, contact_email, locality, region_id, exclude_id=org_id
    )
    if not valid:
        return False, errors, OrgCodes.ORG_VALIDATION

    # Apply changes
    update_fields = ["updated_by", "updated_at"]

    org.name          = name.strip()
    org.contact_email = contact_email.strip()
    org.locality      = locality.strip()
    update_fields    += ["name", "contact_email", "locality"]

    if region_id:
        org.region_id  = region_id
        update_fields += ["region"]
    elif "region" in data and not region_id:
        # Explicitly clearing region (caller sent region: null)
        org.region    = None
        update_fields += ["region"]

    org.updated_by = updated_by_user

    try:
        org.save(update_fields=list(set(update_fields)))
    except Exception as e:
        return False, str(e), OrgCodes.Validation.ORG_UPDATE_FAILED

    org.refresh_from_db()
    return True, _serialize_org(org), OrgCodes.ORG_UPDATED


# ─────────────────────────────────────────────────────────────────────────────
# LIST ORGS
# ─────────────────────────────────────────────────────────────────────────────

def list_organisations_service(search="", page_number=1, page_size=10):
    """
    Paginated list of active organisations with optional name/email/locality search.

    Returns:
        {
          "total_records": int,
          "page_number":   int,
          "page_size":     int,
          "total_pages":   int,
          "data":          [serialized_org, ...]
        }
    """
    from math import ceil
    from django.db.models import Q

    qs = (
        Organisation.objects
        .filter(is_deleted=False, is_active=True)
        .select_related("region")
        .order_by("-created_at")
    )

    if search:
        qs = qs.filter(
            Q(name__icontains=search)          |
            Q(contact_email__icontains=search) |
            Q(locality__icontains=search)
        )

    total_records = qs.count()
    total_pages   = ceil(total_records / page_size) if page_size else 1

    start = (page_number - 1) * page_size
    end   = start + page_size

    return {
        "total_records": total_records,
        "page_number":   page_number,
        "page_size":     page_size,
        "total_pages":   total_pages,
        "data":          [_serialize_org(o) for o in qs[start:end]],
    }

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
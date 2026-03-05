"""
pulse_app/service/tech_weightage_service.py

Tech weightage business logic. No request/Response.
"""
import logging
from django.shortcuts import get_object_or_404
from pulse_app.model.tech_weightage import TechWeightage, get_or_create_defaults
from pulse_app.utils.exception_handler import AppException
from pulse_app.constants.project import ProjectCodes, TechCodes, PECodes, DevOpsCodes

from pulse_app.service.organisation_service import validate_org


logger = logging.getLogger(__name__)


def _serialize(w):
    return {"id": str(w.id), "value": w.value, "label": w.label}


def list_tech_weightage(org_id):
    """Ensure defaults exist and return all weightage options for org."""
    validate_org(org_id)
    get_or_create_defaults(org_id)
    items = TechWeightage.objects.filter(org_id=org_id, is_deleted=False).order_by("value")
    return [_serialize(w) for w in items]


def create_tech_weightage(org_id, value, label, created_by):
    validate_org(org_id)
    """Create a weightage entry. Raises AppException if duplicate value."""
    if TechWeightage.objects.filter(org_id=org_id, value=value, is_deleted=False).exists():
        raise AppException(TechCodes.Validation.TECH_WEIGHTAGE_DUPLICATE)
    w = TechWeightage.objects.create(
        org_id=org_id, value=value, label=label,
        created_by=created_by, updated_by=created_by,
    )
    logger.info("create_tech_weightage org=%s value=%s", org_id, value)
    return _serialize(w)


def update_tech_weightage(weightage_id, org_id, label, updated_by):
    validate_org(org_id)
    """Update label only. Raises AppException if not found."""
    w = get_object_or_404(TechWeightage, id=weightage_id, org_id=org_id, is_deleted=False)
    w.label      = label
    w.updated_by = updated_by
    w.save(update_fields=["label", "updated_by", "updated_at"])
    logger.info("update_tech_weightage id=%s", weightage_id)
    return _serialize(w)


def delete_tech_weightage(weightage_id, org_id, updated_by):
    validate_org(org_id)
    """Soft delete. Returns id string. Raises AppException if not found."""
    w = get_object_or_404(TechWeightage, id=weightage_id, org_id=org_id, is_deleted=False)
    w.is_deleted = True
    w.updated_by = updated_by
    w.save(update_fields=["is_deleted", "updated_by", "updated_at"])
    logger.info("delete_tech_weightage id=%s", weightage_id)
    return str(w.id)
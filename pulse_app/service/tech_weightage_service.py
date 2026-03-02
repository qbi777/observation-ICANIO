"""Tech weightage service: list, create, update, delete. No request/Response."""
from django.shortcuts import get_object_or_404

from pulse_app.model.tech_weightage import TechWeightage, get_or_create_defaults


def serialize_weightage(w):
    return {"id": str(w.id), "value": w.value, "label": w.label}


def list_tech_weightage(org_id):
    """Ensure defaults exist and return all weightage options for org."""
    get_or_create_defaults(org_id)
    items = TechWeightage.objects.filter(org_id=org_id, is_deleted=False).order_by("value")
    return [serialize_weightage(w) for w in items]


def create_tech_weightage(org_id, value, label, created_by):
    """Create a weightage entry. Returns serialized dict. Raises ValueError if duplicate value."""
    existing = TechWeightage.objects.filter(org_id=org_id, value=value, is_deleted=False).first()
    if existing:
        raise ValueError("DUPLICATE")
    w = TechWeightage.objects.create(
        org_id=org_id,
        value=value,
        label=label,
        created_by=created_by,
        updated_by=created_by,
    )
    return serialize_weightage(w)


def update_tech_weightage(weightage_id, org_id, label, updated_by):
    """Update label only. Returns serialized dict."""
    w = get_object_or_404(TechWeightage, id=weightage_id, org_id=org_id, is_deleted=False)
    w.label = label
    w.updated_by = updated_by
    w.save(update_fields=["label", "updated_by", "updated_at"])
    return serialize_weightage(w)


def delete_tech_weightage(weightage_id, org_id, updated_by):
    """Soft delete. Returns id."""
    w = get_object_or_404(TechWeightage, id=weightage_id, org_id=org_id, is_deleted=False)
    w.is_deleted = True
    w.updated_by = updated_by
    w.save(update_fields=["is_deleted", "updated_by", "updated_at"])
    return str(w.id)

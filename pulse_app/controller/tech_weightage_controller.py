# pulse_app/controller/tech_weightage_controller.py
"""
Endpoints:
  GET    /org/<org_id>/tech-weightage                          → list all (auto-seeds defaults)
  POST   /org/<org_id>/users/<user_id>/tech-weightage          → create custom entry
  PUT    /org/<org_id>/users/<user_id>/tech-weightage/<id>     → update label only
  DELETE /org/<org_id>/users/<user_id>/tech-weightage/<id>/delete → soft delete
"""

from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response

from pulse_app.model.tech_weightage import TechWeightage, get_or_create_defaults
from pulse_app.utils.project_response import build_project_response


def _serialize(w):
    return {
        "id":    str(w.id),
        "value": w.value,
        "label": w.label,
    }


# ─────────────────────────────────────────────────────────────────────────────
# GET — List weightage options (auto-seeds defaults if org has none)
# ─────────────────────────────────────────────────────────────────────────────
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_tech_weightage(request, org_id):
    """
    GET /api/v1/org/<org_id>/tech-weightage

    Auto-seeds the 6 default rows for this org if they don't exist yet.
    Returns: [{ id, value, label }] ordered 0 → 5
    """
    get_or_create_defaults(org_id)   # idempotent — safe to call always

    items = TechWeightage.objects.filter(org_id=org_id, is_deleted=False).order_by("value")

    return build_project_response("TECH-WEIGHTAGE-LIST", data=[_serialize(w) for w in items])


# ─────────────────────────────────────────────────────────────────────────────
# POST — Create a new weightage entry
# ─────────────────────────────────────────────────────────────────────────────
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_tech_weightage(request, org_id, user_id):
    """
    POST /api/v1/org/<org_id>/users/<user_id>/tech-weightage
    Body: { "value": 6, "label": "Exceptional" }

    value must be unique per org.
    """
    value = request.data.get("value")
    label = request.data.get("label", "").strip()

    if value is None:
        return build_project_response("TECH-WEIGHTAGE-ERROR",
            errors={"message": "value is required."})
    if not label:
        return build_project_response("TECH-WEIGHTAGE-ERROR",
            errors={"message": "label is required."})

    # Duplicate check
    existing = TechWeightage.objects.filter(org_id=org_id, value=value, is_deleted=False).first()
    if existing:
        return build_project_response("TECH-WEIGHTAGE-DUPLICATE", errors={
            "message": f"A weightage with value {value} already exists.",
            "existing_id": str(existing.id),
        })

    w = TechWeightage.objects.create(
        org_id=org_id,
        value=value,
        label=label,
        created_by=request.user,
        updated_by=request.user,
    )
    return build_project_response("TECH-WEIGHTAGE-001", data=_serialize(w))


# ─────────────────────────────────────────────────────────────────────────────
# PUT — Update label (value is immutable after creation)
# ─────────────────────────────────────────────────────────────────────────────
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_tech_weightage(request, org_id, user_id, weightage_id):
    """
    PUT /api/v1/org/<org_id>/users/<user_id>/tech-weightage/<weightage_id>
    Body: { "label": "Fully Adhered (Updated)" }

    Only label can be updated. value is read-only after creation.
    """
    w = get_object_or_404(TechWeightage, id=weightage_id, org_id=org_id, is_deleted=False)

    label = request.data.get("label", "").strip()
    if not label:
        return build_project_response("TECH-WEIGHTAGE-ERROR",
            errors={"message": "label is required."})

    w.label      = label
    w.updated_by = request.user
    w.save(update_fields=["label", "updated_by", "updated_at"])

    return build_project_response("TECH-WEIGHTAGE-002", data=_serialize(w))


# ─────────────────────────────────────────────────────────────────────────────
# DELETE — Soft delete
# ─────────────────────────────────────────────────────────────────────────────
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_tech_weightage(request, org_id, user_id, weightage_id):
    """
    DELETE /api/v1/org/<org_id>/users/<user_id>/tech-weightage/<weightage_id>/delete
    """
    w = get_object_or_404(TechWeightage, id=weightage_id, org_id=org_id, is_deleted=False)
    w.is_deleted = True
    w.updated_by = request.user
    w.save(update_fields=["is_deleted", "updated_by", "updated_at"])

    return build_project_response("TECH-WEIGHTAGE-003", data={"id": str(w.id)})
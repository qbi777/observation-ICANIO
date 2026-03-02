"""Tech weightage controller: validate → service → response."""
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pulse_app.utils.project_response import build_project_response
from pulse_app.service.tech_weightage_service import (
    list_tech_weightage as service_list,
    create_tech_weightage as service_create,
    update_tech_weightage as service_update,
    delete_tech_weightage as service_delete,
)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_tech_weightage(request, org_id):
    data = service_list(org_id)
    return build_project_response("TECH-WEIGHTAGE-LIST", data=data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_tech_weightage(request, org_id, user_id):
    value = request.data.get("value")
    label = (request.data.get("label") or "").strip()
    if value is None:
        return build_project_response("TECH-WEIGHTAGE-ERROR", errors={"message": "value is required."})
    if not label:
        return build_project_response("TECH-WEIGHTAGE-ERROR", errors={"message": "label is required."})
    try:
        data = service_create(org_id, value, label, request.user)
        return build_project_response("TECH-WEIGHTAGE-001", data=data)
    except ValueError as e:
        if str(e) == "DUPLICATE":
            return build_project_response("TECH-WEIGHTAGE-DUPLICATE", errors={"message": f"A weightage with value {value} already exists."})
        return build_project_response("TECH-WEIGHTAGE-ERROR", errors=str(e))


@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_tech_weightage(request, org_id, user_id, weightage_id):
    label = (request.data.get("label") or "").strip()
    if not label:
        return build_project_response("TECH-WEIGHTAGE-ERROR", errors={"message": "label is required."})
    data = service_update(weightage_id, org_id, label, request.user)
    return build_project_response("TECH-WEIGHTAGE-002", data=data)


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_tech_weightage(request, org_id, user_id, weightage_id):
    id_str = service_delete(weightage_id, org_id, request.user)
    return build_project_response("TECH-WEIGHTAGE-003", data={"id": id_str})

# pulse_app/controller/organisation_controller.py
# Claud -> generated
# pulse_app/controller/organisation_controller.py
"""
Organisation Controller — thin HTTP layer only.
All business logic is in organisation_service.py.

RESPONSE PATTERN:
  Every response — success AND error — goes through success_response().
  No raw Response() calls. Consistent with all other controllers in the project.

ENDPOINTS:
  GET  /api/v1/org/<org_id>                        → get_organisation
  PUT  /api/v1/org/<org_id>/users/<user_id>/update → update_organisation
  GET  /api/v1/organisations                        → list_organisations

NOTE ON CREATION:
  Organisations are NOT created via API.
  The default org is seeded from .env (DEFAULT_ORG_NAME / DEFAULT_ORG_REGION /
  DEFAULT_ORG_LOCALITY) by the seed endpoint or management command only.
"""
from pulse_app.utils.exception_handler import (
    AppException,
    success_response,
    validation_error_response,
)
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.service.organisation_service import (
    get_organisation_service,
    update_organisation_service,
    list_organisations_service,
)
from pulse_app.constants.organisation_codes import OrgCodes
from pulse_app.model.user import User


# ─────────────────────────────────────────────────────────────────────────────
# GET — single organisation
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_organisation(request, org_id):
    """
    GET /api/v1/org/<org_id>

    Success 200:
    {
      "success": true,
      "code":    "ORG-001",
      "message": "Organisation fetched successfully",
      "data": {
        "id":            "<uuid>",
        "name":          "ICANIO",
        "contact_email": "pulseadmin@yopmail.com",
        "locality":      "Chennai",
        "region":        { "id": "<uuid>", "name": "India" },
        "is_active":     true,
        "created_at":    "2026-01-01T00:00:00",
        "updated_at":    "2026-03-01T00:00:00"
      }
    }

    Error 404:
    {
      "success": false,
      "code":    "ORG-NOT-FOUND",
      "message": "Organisation not found",
      "data":    {}
    }
    """
    found, result, code = get_organisation_service(org_id)

    if not found:
        return success_response(code, errors={"message": result})

    return success_response(code, data=result)


# ─────────────────────────────────────────────────────────────────────────────
# PUT — update organisation
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_organisation(request, org_id, user_id):
    """
    PUT /api/v1/org/<org_id>/users/<user_id>/update

    Partial update — only send the fields you want to change.
    Fields not in the body keep their current stored values.

    Request body (all optional, at least one expected):
    {
      "name":          "ICANIO",
      "contact_email": "newemail@icanio.com",
      "locality":      "Bangalore",
      "region":        "<region_uuid>"   // omit to keep current; null to clear
    }

    Success 200:
    {
      "success": true,
      "code":    "ORG-003",
      "message": "Organisation updated successfully",
      "data":    { ...updated org... }
    }

    Validation error 400:
    {
      "success": false,
      "code":    "ORG-VALIDATION",
      "message": "Validation failed",
      "errors": {
        "name":          "An organisation named 'X' already exists.",
        "contact_email": "Enter a valid email address."
      }
    }

    Not found 404:
    {
      "success": false,
      "code":    "ORG-NOT-FOUND",
      "message": "Organisation not found",
      "errors":  { "message": "Organisation not found." }
    }
    """
    # Resolve the user making the change (for audit trail)
    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return success_response(
            OrgCodes.Validation.ORG_VALIDATION_ERROR,
            errors={"user_id": "User not found for the given user_id."},
        )

    ok, result, code = update_organisation_service(
        org_id=org_id,
        data=request.data,
        updated_by_user=user,
    )

    if not ok:
        # result is a dict (field-level validation errors) or a plain string
        if isinstance(result, dict):
            return success_response(code, errors=result)
        return success_response(code, errors={"message": result})

    return success_response(code, data=result)


# ─────────────────────────────────────────────────────────────────────────────
# GET — list organisations
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_organisations(request):
    """
    GET /api/v1/organisations?search=ICANIO&page_number=1&page_size=10

    Query params:
      search       optional  — filters name / email / locality
      page_number  default 1
      page_size    default 10

    Success 200:
    {
      "success": true,
      "code":    "ORG-002",
      "message": "Organisations fetched successfully",
      "data": {
        "total_records": 1,
        "page_number":   1,
        "page_size":     10,
        "total_pages":   1,
        "data": [
          {
            "id":            "<uuid>",
            "name":          "ICANIO",
            "contact_email": "pulseadmin@yopmail.com",
            "locality":      "Chennai",
            "region":        { "id": "<uuid>", "name": "India" },
            "is_active":     true,
            "created_at":    "...",
            "updated_at":    "..."
          }
        ]
      }
    }
    """
    search      = request.query_params.get("search",      "").strip()
    page_number = int(request.query_params.get("page_number", 1))
    page_size   = int(request.query_params.get("page_size",   10))

    result = list_organisations_service(
        search=search,
        page_number=page_number,
        page_size=page_size,
    )

    return success_response(OrgCodes.Success.ORG_LIST_FETCHED_SUCCESSFULLY, data=result)
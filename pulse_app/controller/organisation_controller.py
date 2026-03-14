# pulse_app/controller/organisation_controller.py

"""
Organisation Controller — thin HTTP layer only.
All business logic is in organisation_service.py.

URL DESIGN (register exactly these two paths in base_controller.py):

  path("organisations",         organisations, name="org-list"),
  path("org/<uuid:org_id>",     org_detail,    name="org-detail"),

METHODS:
  GET    /organisations                → list
  POST   /organisations                → create
  GET    /org/<org_id>                 → get detail
  PUT    /org/<org_id>                 → update (partial — send only changed fields)
  DELETE /org/<org_id>                 → soft-delete
"""

import logging

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.utils.exception_handler import (
    success_response,
    validation_error_response,
    AppException,
)
from pulse_app.service.organisation_service import (
    list_organisations_service,
    create_organisation_service,
    get_organisation_service,
    update_organisation_service,
    delete_organisation_service,
)
from pulse_app.serializers.organisation_serializer import (
    OrganisationCreateSerializer,
    OrganisationUpdateSerializer,
)
from pulse_app.constants.organisation_codes import OrgCodes

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# /organisations   →  GET (list) + POST (create)
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def organisations(request):
    """
    GET  /api/v1/organisations?search=&page_number=1&page_size=10
    POST /api/v1/organisations
    """

    # ── LIST ──────────────────────────────────────────────────────────────────
    if request.method == "GET":
        try:
            search      = request.query_params.get("search",      "").strip()
            page_number = int(request.query_params.get("page_number", 1))
            page_size   = int(request.query_params.get("page_size",  10))

            logger.info("list_organisations called by user=%s", request.user.id)

            result = list_organisations_service(
                search=      search,
                page_number= page_number,
                page_size=   page_size,
            )
            return success_response(
                OrgCodes.Success.ORG_LIST_FETCHED_SUCCESSFULLY,
                data=result
            )

        except AppException:
            raise

        except Exception as e:
            logger.exception(
                "list_organisations unexpected error | user=%s | error=%s",
                request.user.id, str(e)
            )
            raise AppException(OrgCodes.Error.INTERNAL_SERVER_ERROR)

    # ── CREATE ────────────────────────────────────────────────────────────────
    elif request.method == "POST":
        try:
            serializer = OrganisationCreateSerializer(data=request.data)
            if not serializer.is_valid():
                return validation_error_response(serializer.errors)

            logger.info("create_organisation called by user=%s", request.user.id)

            result = create_organisation_service(
                serializer.validated_data,
                request.user
            )
            return success_response(
                OrgCodes.Success.ORG_CREATED_SUCCESSFULLY,
                data=result
            )

        except AppException:
            raise

        except Exception as e:
            logger.exception(
                "create_organisation unexpected error | user=%s | error=%s",
                request.user.id, str(e)
            )
            raise AppException(OrgCodes.Error.INTERNAL_SERVER_ERROR)


# ─────────────────────────────────────────────────────────────────────────────
# /org/<org_id>   →  GET (detail) + PUT (update) + DELETE (soft-delete)
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["GET", "PUT", "DELETE"])
@permission_classes([IsAuthenticated])
def org_detail(request, org_id):
    """
    GET    /api/v1/org/<org_id>
    PUT    /api/v1/org/<org_id>
    DELETE /api/v1/org/<org_id>
    """

    # ── GET DETAIL ────────────────────────────────────────────────────────────
    if request.method == "GET":
        try:
            logger.info(
                "get_organisation called org=%s by user=%s",
                org_id, request.user.id
            )
            result = get_organisation_service(org_id)
            return success_response(
                OrgCodes.Success.ORG_FETCHED_SUCCESSFULLY,
                data=result
            )

        except AppException:
            raise

        except Exception as e:
            logger.exception(
                "get_organisation unexpected error | org=%s | error=%s",
                org_id, str(e)
            )
            raise AppException(OrgCodes.Error.INTERNAL_SERVER_ERROR)

    # ── UPDATE ────────────────────────────────────────────────────────────────
    elif request.method == "PUT":
        try:
            serializer = OrganisationUpdateSerializer(data=request.data)
            if not serializer.is_valid():
                return validation_error_response(serializer.errors)

            logger.info(
                "update_organisation called org=%s by user=%s",
                org_id, request.user.id
            )
            result = update_organisation_service(
                org_id=          org_id,
                data=            serializer.validated_data,
                updated_by_user= request.user,
            )
            return success_response(
                OrgCodes.Success.ORG_UPDATED_SUCCESSFULLY,
                data=result
            )

        except AppException:
            raise

        except Exception as e:
            logger.exception(
                "update_organisation unexpected error | org=%s | error=%s",
                org_id, str(e)
            )
            raise AppException(OrgCodes.Error.INTERNAL_SERVER_ERROR)

    # ── DELETE ────────────────────────────────────────────────────────────────
    elif request.method == "DELETE":
        try:
            logger.info(
                "delete_organisation called org=%s by user=%s",
                org_id, request.user.id
            )
            result = delete_organisation_service(org_id, request.user)
            return success_response(
                OrgCodes.Success.ORG_DELETED_SUCCESSFULLY,
                data=result
            )

        except AppException:
            raise

        except Exception as e:
            logger.exception(
                "delete_organisation unexpected error | org=%s | error=%s",
                org_id, str(e)
            )
            raise AppException(OrgCodes.Error.INTERNAL_SERVER_ERROR)
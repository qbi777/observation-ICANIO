"""
pulse_app/controller/role_controller.py

Thin HTTP layer for role dropdown endpoint.
"""
import logging

from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from pulse_app.serializers.role import RoleDropdownSerializer
from pulse_app.service.role_service import list_roles as get_roles_list
from pulse_app.utils.exception_handler import success_response

logger = logging.getLogger(__name__)


@extend_schema(
    summary="Roles Dropdown",
    description="Get all available roles.",
    tags=["Dropdown"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_roles(request):
    """Fetch all roles via role_service — AppException propagates to global handler."""
    logger.info("list_roles called")
    roles = get_roles_list()
    serializer = RoleDropdownSerializer(roles, many=True)
    return success_response("USER-DROPDOWN-001", data=serializer.data)

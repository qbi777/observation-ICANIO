"""Role service: list roles. No request/Response."""
from pulse_app.model.role import Role


def list_roles():
    """Return non-deleted roles for dropdown."""
    return Role.objects.filter(is_deleted=False)

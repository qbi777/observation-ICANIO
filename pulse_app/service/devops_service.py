"""DevOps dropdown service. No request/Response."""
from pulse_app.model.user import User


def get_devops_dropdown_users(org_id):
    """Return users with designation DevOps Engineer or Senior DevOps Engineer for org."""
    return User.objects.filter(
        personal_profile__designation__name__in=["DevOps Engineer", "Senior DevOps Engineer"],
        personal_profile__designation__is_deleted=False,
        organization_id=org_id,
        is_deleted=False,
    ).distinct()

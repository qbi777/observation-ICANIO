"""Tech lead dropdown service. No request/Response."""
from pulse_app.model.user import User


def get_tech_leads(org_id):
    """Return users with designation Tech Lead for org."""
    return User.objects.filter(
        personal_profile__designation__name__iexact="Tech Lead",
        personal_profile__designation__is_deleted=False,
        organization_id=org_id,
        is_deleted=False,
    ).distinct()

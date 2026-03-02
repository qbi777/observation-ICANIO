"""Region service: list regions. No request/Response."""
from pulse_app.model.region import Region


def list_regions():
    """Return all regions for dropdown."""
    return Region.objects.all()

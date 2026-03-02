from django.db.models import Q
from math import ceil
from pulse_app.model import Project
from pulse_app.serializers.project_hub_serializer import ProjectHubSerializer


def get_projects_hub_service(body, org_id):
    """
    Business logic for projects hub list. Accepts only required data (body dict, org_id).
    body: dict with optional keys: page, page_size, filter (search, client_id, project_id, status_id).
    """
    page = int(body.get("page", 1))
    page_size = int(body.get("page_size", 10))
    filters = body.get("filter") or {}

    search = filters.get("search")
    client_id = filters.get("client_id")
    project_id = filters.get("project_id")
    status_id = filters.get("status_id")

    queryset = Project.objects.select_related(
        "client", "project_status"
    ).filter(
        organization_id=org_id,
        is_deleted=False,
        is_active=True
    )

    # 🔍 Search
    if search:
        queryset = queryset.filter(
            Q(name__icontains=search) |
            Q(client__name__icontains=search)
        )

    # 🎯 Independent Filters
    if client_id:
        queryset = queryset.filter(client_id=client_id)

    if project_id:
        queryset = queryset.filter(id=project_id)

    if status_id:
        queryset = queryset.filter(project_status_id=status_id)

    total_records = queryset.count()
    total_pages = ceil(total_records / page_size) if page_size else 1
    queryset = queryset.order_by("-created_at")
    start = (page - 1) * page_size
    end = start + page_size
    response_data = []

    for project in queryset[start:end]:

        technical, execution, devops, consolidated = (
            ProjectHubSerializer.generate_scores()
        )

        response_data.append({
            "project_id": project.id,
            "project_name": project.name,
            "client_id": project.client.id if project.client else None,
            "client_name": project.client.name if project.client else None,
            "technical": technical,
            "execution": execution,
            "devops": devops,
            "consolidated": consolidated,
            "status_id": project.project_status.id if project.project_status else None,
            "status_name": project.project_status.name if project.project_status else None
        })

    return {
        "status": True,
        "message": "Projects fetched successfully",
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total_records": total_records,
            "total_pages": total_pages
        },
        "data": response_data
    }
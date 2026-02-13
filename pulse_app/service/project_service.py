from django.db import transaction
from pulse_app.model.project import Project
from pulse_app.model.project_resource_requirements import ProjectResourceRequirement


@transaction.atomic
def create_project_service(payload, org_id, client_id, user_id):
    """
    Creates:
      1. Project
      2. Project resource requirements
    """

    # 1️⃣ Create Project
    project = Project.objects.create(
        name=payload['project_name'],
        project_scope=payload.get('project_scope'),
        project_description=payload.get('description'),

        organization_id=org_id,
        client_id=client_id,

        project_type_id=payload['project_type_id'],
        project_status_id=payload['status_id'],
        delivery_manager_id=payload['delivery_manager_id'],

        start_date=payload['start_date'],
        end_date=payload.get('end_date'),

        created_by_id=user_id,
        updated_by_id=user_id,

        is_active=True,
        is_deleted=False
    )

    # 2️⃣ Insert Resource Requirements
    resources = payload.get("resources", [])

    resource_objs = []
    for res in resources:
        resource_objs.append(
            ProjectResourceRequirement(
                organisation_id=org_id,
                project=project,   # Auto sets project_id
                designation_id=res['role_id'],  # mapping role_id → designation_id
                count=res['count'],
                amount=res['amount'],
                created_by_id=user_id,
                modified_by_id=user_id
            )
        )

    ProjectResourceRequirement.objects.bulk_create(resource_objs)

    return project.id
from django.db.models import Q
from math import ceil
from pulse_app.models import Project
from pulse_app.serializers.project_hub_serializer import ProjectHubSerializer


def get_projects_hub_service(request, org_id):

<<<<<<< Updated upstream
    search = request.GET.get("search")
    status_id = request.GET.get("status_id")
    project_id = request.GET.get("project_id")
    client_id = request.GET.get("client_id")
=======
    body = request.data
>>>>>>> Stashed changes

    page = int(body.get("page", 1))
    page_size = int(body.get("page_size", 10))

<<<<<<< Updated upstream
    queryset = Project.objects.filter(
        organization_id=org_id,
        is_deleted=False
    ).select_related("client", "project_status")
=======
    filters = body.get("filter", {})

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
>>>>>>> Stashed changes

    # 🔍 Search
    if search:
        queryset = queryset.filter(
            Q(name__icontains=search) |
            Q(client__name__icontains=search)
        )

<<<<<<< Updated upstream
    # 🎯 Filters (All Optional & Independent)

    if status_id:
        queryset = queryset.filter(project_status_id=status_id)
=======
    # 🎯 Filters
    if client_id:
        queryset = queryset.filter(client_id=client_id)
>>>>>>> Stashed changes

    if project_id:
        queryset = queryset.filter(id=project_id)

    if status_id:
        queryset = queryset.filter(project_status_id=status_id)

    total_records = queryset.count()
    total_pages = ceil(total_records / page_size) if page_size else 1

    start = (page - 1) * page_size
    end = start + page_size

    queryset = queryset.order_by("created_at")[start:end]

    response_data = []

    for project in queryset:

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
<<<<<<< Updated upstream
            "status_id": project.project_status.id,
            "status_name": project.project_status.name
=======
            "status_id": project.project_status.id if project.project_status else None,
            "status_name": project.project_status.name if project.project_status else None
>>>>>>> Stashed changes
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
<<<<<<< Updated upstream
        "data": data
    }
=======
        "data": response_data
    }
>>>>>>> Stashed changes

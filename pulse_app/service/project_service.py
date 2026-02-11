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

# pulse_app/service/resource_allocation_service.py

import logging
from datetime import date

from pulse_app.model.user import User
from pulse_app.model.designation_role import Designation
from pulse_app.model.project import Project
from pulse_app.model.project_assignment import ProjectAssignment
from pulse_app.model.project_assignment_extension import ProjectAssignmentExtension
from pulse_app.model.project_resource_requirements import ProjectResourceRequirement


from pulse_app.service.organisation_service import validate_org


logger = logging.getLogger(__name__)


def _is_fixed_project(project):
    pt = project.project_type
    if not pt:
        return False
    if hasattr(pt, 'name'):
        return pt.name.upper() == 'FIXED'
    return str(pt).upper() == 'FIXED'


class ResourceAllocationService:


    # METHOD 1: GET

    @staticmethod
    def get_project_allocation_overview(project_id, org_id):
        validate_org(org_id)
        project = Project.objects.filter(
            id=project_id,
            organization_id=org_id,
            is_deleted=False,
            is_active=True,
        ).select_related(
            'client',
            'delivery_manager',
            'project_type',
        ).prefetch_related(
            'resource_requirements__designation',
        ).first()

        if not project:
            return None

        if _is_fixed_project(project):
            return {'is_fixed': True}

        delivery_manager = project.delivery_manager
        if not delivery_manager:
            logger.warning(f"Project {project_id} has no delivery manager")
            return None

        dm_user_id = delivery_manager.id

        already_allocated_ids = set(
            ProjectAssignment.objects.filter(
                project_id=project_id,
                is_active=True,
            ).values_list('user_id', flat=True)
        )

        requirements = []

        for req in project.resource_requirements.filter(
            is_deleted=False
        ).select_related('designation'):

            if not req.designation:
                continue

            designation_id = req.designation.id

            # ALL employees under DM
            all_employees_qs = User.objects.filter(
                organization_id=org_id,
                is_active=True,
                is_deleted=False,
                reporting_to_id=dm_user_id,
                personal_profile__designation_id=designation_id,
                personal_profile__is_active=True,
            ).distinct()

            employees = [
                {
                    'id': str(u.id),
                    'name': f"{u.first_name} {u.last_name}".strip(),
                    'is_allocated': u.id in already_allocated_ids,
                }
                for u in all_employees_qs
            ]

            # Allocated employees for THIS designation
            allocated_qs = ProjectAssignment.objects.filter(
                project_id=project_id,
                designation_id=designation_id,
                is_active=True,
            ).select_related('user').order_by('created_at')

            allocated_count = allocated_qs.count()
            remaining_count = max(req.count - allocated_count, 0)
            allocated_employees = []

            for assignment in allocated_qs:


                extensions = ProjectAssignmentExtension.objects.filter(
                    project_id=project_id,
                    user=assignment.user,
                ).order_by('created_at')

                allocation_dates = []

                if not extensions.exists():

                    allocation_dates.append({
                        'id': None,
                        'start_date': None,
                        'end_date': None,
                        'percentage': None,
                    })
                else:
                    for idx, ext in enumerate(extensions):
                        if idx == 0:
                            # Main date
                            allocation_dates.append({
                                'id': str(ext.id),
                                'start_date': str(ext.start_date) if ext.start_date else None,
                                'end_date': str(ext.end_date) if ext.end_date else None,
                                'percentage': ext.percentage,
                            })
                        else:
                            # Extension dates
                            allocation_dates.append({
                                'id': str(ext.id),
                                'extended_start_date': str(ext.start_date) if ext.start_date else None,
                                'extended_end_date': str(ext.end_date) if ext.end_date else None,
                                'percentage': ext.percentage,
                            })

                allocated_employees.append({
                    'id': str(assignment.user.id),
                    'name': f"{assignment.user.first_name} {assignment.user.last_name}".strip(),
                    'assignment_id': str(assignment.id),
                    'allocation_dates': allocation_dates,
                })

            requirements.append({
                'name': req.designation.name,
                'designation_id': str(designation_id),
                'count': req.count,
                'allocated_count': allocated_count,
                'remaining_count': remaining_count,
                'employees': employees,
                'allocated_employees': allocated_employees,
            })

        return {
            'is_fixed': False,
            'project_id': str(project.id),
            'project_name': project.name,
            'project_type': {
                'id': str(project.project_type.id),
                'name': project.project_type.name,
            } if project.project_type else None,
            'start_date': str(project.start_date) if project.start_date else None,
            'end_date': str(project.end_date) if project.end_date else None,
            'extension_start_date': None,
            'extension_end_date': None,
            'client': {
                'id': str(project.client.id),
                'name': project.client.name,
            } if project.client else None,
            'delivery_manager': {
                'id': str(delivery_manager.id),
                'name': f"{delivery_manager.first_name} {delivery_manager.last_name}".strip(),
            },
            'requirements': requirements,
        }


    # METHOD 2: POST — Save Bulk Allocation

    @staticmethod
    def save_bulk_allocation(project_id, org_id, allocations, performed_by=None):
        validate_org(org_id)
        project = Project.objects.filter(
            id=project_id,
            organization_id=org_id,
            is_deleted=False,
            is_active=True,
        ).select_related('project_type').first()

        if not project:
            return {'status': False, 'message': 'Project not found.', 'data': []}

        if _is_fixed_project(project):
            return {
                'status': False,
                'message': 'Resource allocation is not allowed for Fixed type projects.',
                'data': [],
            }

        today = date.today()

        for item in allocations:
            designation_id = item.get('designation_id')
            users          = item.get('users', [])

            designation = Designation.objects.filter(
                id=designation_id,
                organisation_id=org_id,
                is_deleted=False,
            ).first()

            if not designation:
                logger.warning(f'Designation {designation_id} not found, skipping')
                continue

            for user_item in users:
                uid             = user_item.get('id')
                allocated_dates = user_item.get('allocated_dates', [])

                employee = User.objects.filter(
                    id=uid,
                    organization_id=org_id,
                    is_active=True,
                    is_deleted=False,
                ).first()

                if not employee:
                    logger.warning(f'User {uid} not found, skipping')
                    continue


                if not allocated_dates:
                    return {
                        'status': False,
                        'message': f'allocated_dates is required for user {uid}.',
                        'data': [],
                    }

                # Date validation
                prev_end = None

                for idx, entry in enumerate(allocated_dates):
                    try:
                        s = date.fromisoformat(str(entry['start_date'])) if entry.get('start_date') else None
                        e = date.fromisoformat(str(entry['end_date']))   if entry.get('end_date')   else None
                    except ValueError:
                        return {
                            'status': False,
                            'message': f'Invalid date format in allocated_dates[{idx}] for user {uid}.',
                            'data': [],
                        }


                    if not s:
                        return {
                            'status': False,
                            'message': f'start_date is required in allocated_dates[{idx}] for user {uid}.',
                            'data': [],
                        }
                    if not e:
                        return {
                            'status': False,
                            'message': f'end_date is required in allocated_dates[{idx}] for user {uid}.',
                            'data': [],
                        }

                    if idx == 0:
                        # Main date validations
                        if s < today:
                            return {
                                'status': False,
                                'message': f'Start date must be today or a future date for user {uid}.',
                                'data': [],
                            }
                        if e <= s:
                            return {
                                'status': False,
                                'message': f'End date must be after start date for user {uid}.',
                                'data': [],
                            }
                    else:
                        # Extension validations
                        if prev_end and s <= prev_end:
                            return {
                                'status': False,
                                'message': f'Extension start date must be after previous end date for user {uid}.',
                                'data': [],
                            }
                        if e <= s:
                            return {
                                'status': False,
                                'message': f'Extension end date must be after extension start date for user {uid}.',
                                'data': [],
                            }

                    prev_end = e

                # Create ProjectAssignment
                assignment_exists = ProjectAssignment.objects.filter(
                    project=project,
                    user=employee,
                    is_active=True,
                ).exists()

                if not assignment_exists:
                    ProjectAssignment.objects.create(
                        organisation_id=org_id,
                        project=project,
                        user=employee,
                        designation=designation,
                        is_active=True,
                        created_by=performed_by,
                        updated_by=performed_by,
                    )

                # Create ProjectAssignmentExtension per date

                for entry in allocated_dates:
                    try:
                        s = date.fromisoformat(str(entry['start_date']))
                        e = date.fromisoformat(str(entry['end_date']))
                    except ValueError:
                        continue

                    ProjectAssignmentExtension.objects.create(
                        project=project,
                        user=employee,
                        start_date=s,
                        end_date=e,
                        percentage=entry.get('percentage'),
                        created_by=performed_by,
                        updated_by=performed_by,
                    )

                logger.info(
                    f'✓ Allocated | project={project.id} | '
                    f'user={employee.id} | designation={designation.id}'
                )

        return {
            'status': True,
            'message': 'Resource allocated successfully.',
            'data': [],
        }



    # METHOD 3: PATCH — Extend Allocation

    @staticmethod
    def extend_allocation(project_id, org_id, extensions, performed_by=None):
        validate_org(org_id)
        project = Project.objects.filter(
            id=project_id,
            organization_id=org_id,
            is_deleted=False,
            is_active=True,
        ).select_related('project_type').first()

        if not project:
            return {'status': False, 'message': 'Project not found.', 'data': []}

        if _is_fixed_project(project):
            return {
                'status': False,
                'message': 'Resource allocation is not allowed for Fixed type projects.',
                'data': [],
            }

        for item in extensions:
            assignment_id = item.get('assignment_id')
            ext_start     = item.get('start_date')
            ext_end       = item.get('end_date')
            percentage    = item.get('percentage')

            try:
                ext_start = date.fromisoformat(str(ext_start)) if ext_start else None
                ext_end   = date.fromisoformat(str(ext_end))   if ext_end   else None
            except ValueError:
                return {
                    'status': False,
                    'message': f'Invalid date format for assignment {assignment_id}.',
                    'data': [],
                }

            assignment = ProjectAssignment.objects.filter(
                id=assignment_id,
                project_id=project_id,
                is_active=True,
            ).select_related('user').first()

            if not assignment:
                return {
                    'status': False,
                    'message': f'Assignment {assignment_id} not found.',
                    'data': [],
                }

            # Get last extension end date
            last_extension = ProjectAssignmentExtension.objects.filter(
                project_id=project_id,
                user=assignment.user,
            ).order_by('-created_at').first()

            if not last_extension:
                return {
                    'status': False,
                    'message': 'No existing allocation found. Cannot extend.',
                    'data': [],
                }

            last_end = last_extension.end_date

            if not ext_start:
                return {'status': False, 'message': 'Extension start_date is required.', 'data': []}

            if not ext_end:
                return {'status': False, 'message': 'Extension end_date is required.', 'data': []}

            if last_end and ext_start <= last_end:
                return {
                    'status': False,
                    'message': f'Extension start date must be after current end date ({last_end}).',
                    'data': [],
                }

            if ext_end <= ext_start:
                return {
                    'status': False,
                    'message': 'Extension end date must be after extension start date.',
                    'data': [],
                }

            ProjectAssignmentExtension.objects.create(
                project=project,
                user=assignment.user,
                start_date=ext_start,
                end_date=ext_end,
                percentage=percentage,
                created_by=performed_by,
                updated_by=performed_by,
            )

            logger.info(
                f'✓ Extended | project={project.id} | '
                f'user={assignment.user.id} | {ext_start} → {ext_end}'
            )

        return {
            'status': True,
            'message': 'Allocation extended successfully.',
            'data': [],
        }
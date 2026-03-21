# pulse_app/service/resource_allocation_service.py

import logging
from datetime import date, timedelta

from django.db.models import Sum

from pulse_app.model.user import User
from pulse_app.model.designation_role import Designation
from pulse_app.model.project import Project
from pulse_app.model.project_assignment import ProjectAssignment
from pulse_app.model.project_assignment_extension import ProjectAssignmentExtension
from pulse_app.model.project_resource_requirements import ProjectResourceRequirement
from pulse_app.constants.resource_allocation_codes import ResourceAllocationCodes

logger = logging.getLogger(__name__)


class ResourceAllocationService:

    # ─────────────────────────────────────────────
    # METHOD 1: GET
    # ─────────────────────────────────────────────

    @staticmethod
    def get_project_allocation_overview(project_id, org_id):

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
            return {'ok': False, 'code': ResourceAllocationCodes.NotFound.PROJECT_NOT_FOUND}

        delivery_manager = project.delivery_manager
        if not delivery_manager:
            return {'ok': False, 'code': ResourceAllocationCodes.NotFound.PROJECT_NOT_FOUND}

        dm_user_id = delivery_manager.id

        already_allocated_ids = set(
            ProjectAssignment.objects.filter(
                project_id=project_id,
                is_active=True,
                is_deleted=False,
            ).values_list('user_id', flat=True)
        )

        requirements = []

        for req in project.resource_requirements.filter(
            is_deleted=False
        ).select_related('designation', 'billing_type'):

            if not req.designation:
                continue

            designation_id = req.designation.id

            all_employees_qs = User.objects.filter(
                organization_id=org_id,
                is_active=True,
                is_deleted=False,
                reporting_to_id=dm_user_id,
                personal_profile__designation_id=designation_id,
                personal_profile__is_active=True,
            ).select_related('skill_profile').distinct()

            employees = [
                {
                    'user_id': str(u.id),
                    'name': f"{u.first_name} {u.last_name}".strip(),
                    'experience_years': (
                        float(u.skill_profile.total_experience)
                        if hasattr(u, 'skill_profile') and u.skill_profile
                        else None
                    ),
                    'is_active': u.is_active,
                }
                for u in all_employees_qs
            ]

            allocated_qs = ProjectAssignment.objects.filter(
                project_id=project_id,
                designation_id=designation_id,
                is_active=True,
                is_deleted=False,
            ).select_related('user').order_by('created_at')

            allocated_count = allocated_qs.count()
            remaining_count = max(req.count - allocated_count, 0)

            allocated_employees = [
                {
                    'assignment_id':        str(a.id),
                    'user_id':              str(a.user.id),
                    'name':                 f"{a.user.first_name} {a.user.last_name}".strip(),
                    'start_date':           str(a.start_date) if a.start_date else None,
                    'end_date':             str(a.end_date) if a.end_date else None,
                    'extension_start_date': str(a.extension_start_date) if a.extension_start_date else None,
                    'extension_end_date':   str(a.extension_end_date) if a.extension_end_date else None,
                    'is_active':            a.is_active,
                }
                for a in allocated_qs
            ]

            is_billable = req.is_billable
            amount      = float(req.amount) if is_billable and req.amount else None

            requirements.append({
                'requirement_id':   str(req.id),
                'designation_id':   str(designation_id),
                'designation_name': req.designation.name,
                'count':            req.count,
                'percentage':       req.percentage,
                'experience':       float(req.experience) if req.experience else None,
                'billing_type':     'billable' if is_billable else 'non-billable',
                'billing_based':    req.billing_type.name if req.billing_type else None,
                'amount':           amount,
                'allocated_count':  allocated_count,
                'remaining_count':  remaining_count,
                'employees':        employees,
                'allocated_employees': allocated_employees,
            })

        return {
            'ok': True,
            'data': {
                'project': {
                    'id':                    str(project.id),
                    'name':                  project.name,
                    'client':                project.client.name if project.client else None,
                    'project_type':          project.project_type.name if project.project_type else None,
                    'start_date':            str(project.start_date) if project.start_date else None,
                    'end_date':              str(project.end_date) if project.end_date else None,
                    'delivery_manager_id':   str(delivery_manager.id),
                    'delivery_manager_name': f"{delivery_manager.first_name} {delivery_manager.last_name}".strip(),
                },
                'requirements': requirements,
            }
        }

    # ─────────────────────────────────────────────
    # METHOD 2: POST — Save Allocation
    # ─────────────────────────────────────────────

    @staticmethod
    def save_bulk_allocation(project_id, org_id, allocations, performed_by=None):

        project = Project.objects.filter(
            id=project_id,
            organization_id=org_id,
            is_deleted=False,
            is_active=True,
        ).first()

        if not project:
            return {
                'ok':       False,
                'code':     ResourceAllocationCodes.NotFound.PROJECT_NOT_FOUND,
                'warnings': [],
            }

        warnings = []

        for item in allocations:
            designation_id = item.get('designation_id')
            requirement_id = item.get('requirement_id')
            users          = item.get('users', [])

            designation = Designation.objects.filter(
                id=str(designation_id),
                organisation_id=org_id,
                is_deleted=False,
            ).first()

            if not designation:
                logger.warning(f'Designation {designation_id} not found, skipping')
                continue

            requirement = ProjectResourceRequirement.objects.filter(
                id=str(requirement_id),
            ).first() if requirement_id else None

            for user_item in users:
                uid             = user_item.get('id')
                allocated_dates = user_item.get('allocated_dates', [])
                amount          = user_item.get('amount')

                employee = User.objects.filter(
                    id=str(uid),
                    organization_id=org_id,
                    is_active=True,
                    is_deleted=False,
                ).first()

                if not employee:
                    logger.warning(f'User {uid} not found or inactive, skipping')
                    continue

                if not allocated_dates:
                    continue

                entry = allocated_dates[0]
                s     = entry.get('start_date')
                e     = entry.get('end_date')

                # ── Over-allocation check ──────────────────────────
                new_pct = requirement.percentage if requirement and requirement.percentage else 100

                existing_pct = ProjectAssignment.objects.filter(
                    user=employee,
                    is_active=True,
                    is_deleted=False,
                ).exclude(
                    project_id=project_id,
                ).aggregate(
                    total=Sum('project_requirement__percentage')
                )['total'] or 0

                total_pct = existing_pct + new_pct

                if total_pct > 100:
                    warnings.append({
                        'user_id':     str(employee.id),
                        'user_name':   f"{employee.first_name} {employee.last_name}".strip(),
                        'current_pct': existing_pct,
                        'new_pct':     new_pct,
                        'total_pct':   total_pct,
                        'message':     f"{employee.first_name} {employee.last_name} will be {total_pct}% allocated",
                    })

                # Skip if already allocated
                if ProjectAssignment.objects.filter(
                    project=project,
                    user=employee,
                    is_active=True,
                    is_deleted=False,
                ).exists():
                    logger.info(f'{employee.email} already allocated, skipping')
                    continue

                # ── Create ProjectAssignment ───────────────────────
                assignment = ProjectAssignment.objects.create(
                    organisation_id=org_id,
                    project=project,
                    user=employee,
                    designation=designation,
                    project_requirement=requirement,
                    start_date=s,
                    end_date=e,
                    extension_start_date=None,
                    extension_end_date=None,
                    is_active=True,
                    is_deleted=False,
                    created_by=performed_by,
                    updated_by=performed_by,
                )

                # ── Initial log ────────────────────────────────────
                ProjectAssignmentExtension.objects.create(
                    assignment=assignment,
                    start_date=s,
                    end_date=e,
                    extension_start_date=None,
                    extension_end_date=None,
                    created_by=performed_by,
                    updated_by=performed_by,
                )

                logger.info(
                    f'✓ Allocated | project={project.id} | '
                    f'user={employee.id} | designation={designation.id}'
                )

        return {
            'ok':       True,
            'warnings': warnings,
        }

    # ─────────────────────────────────────────────
    # METHOD 3: PATCH — Extend Allocation
    # ─────────────────────────────────────────────

    @staticmethod
    def extend_allocation(project_id, org_id, extensions, performed_by=None):

        project = Project.objects.filter(
            id=project_id,
            organization_id=org_id,
            is_deleted=False,
            is_active=True,
        ).first()

        if not project:
            return {'ok': False, 'code': ResourceAllocationCodes.NotFound.PROJECT_NOT_FOUND}

        today   = date.today()
        results = []

        for item in extensions:
            assignment_id = item.get('assignment_id')
            ext_start     = item.get('extension_start_date')
            ext_end       = item.get('extension_end_date')

            assignment = ProjectAssignment.objects.filter(
                id=str(assignment_id),
                project_id=project_id,
                is_active=True,
                is_deleted=False,
            ).first()

            if not assignment:
                return {
                    'ok':            False,
                    'code':          ResourceAllocationCodes.NotFound.ASSIGNMENT_NOT_FOUND,
                    'assignment_id': str(assignment_id),
                }

            # ── 1-Week Rule ────────────────────────────────────────
            if assignment.end_date:
                allowed_from = assignment.end_date - timedelta(days=7)
                if today < allowed_from:
                    return {
                        'ok':           False,
                        'code':         ResourceAllocationCodes.Validation.EXTENSION_TOO_EARLY,
                        'allowed_from': str(allowed_from),
                    }

            # ── ext_start > assignment.end_date ───────────────────
            if assignment.end_date and ext_start <= assignment.end_date:
                return {
                    'ok':       False,
                    'code':     ResourceAllocationCodes.Validation.EXTENSION_START_INVALID,
                    'end_date': str(assignment.end_date),
                }

            # ── ext_end > ext_start ───────────────────────────────
            if ext_end <= ext_start:
                return {
                    'ok':   False,
                    'code': ResourceAllocationCodes.Validation.EXTENSION_END_INVALID,
                }

            # ── Save ───────────────────────────────────────────────
            assignment.extension_start_date = ext_start
            assignment.extension_end_date   = ext_end
            assignment.updated_by           = performed_by
            assignment.save()

            logger.info(f'✓ Extended | assignment={assignment.id} | {ext_start} → {ext_end}')

            results.append({
                'assignment_id':        str(assignment.id),
                'extension_start_date': str(ext_start),
                'extension_end_date':   str(ext_end),
            })

        return {
            'ok':  True,
            'data': results[0] if len(results) == 1 else results,
        }

    # ─────────────────────────────────────────────
    # METHOD 4: CRON — Auto Apply Extension
    # ─────────────────────────────────────────────

    @staticmethod
    def apply_extensions_cron():

        today = date.today()

        assignments = ProjectAssignment.objects.filter(
            end_date__lt=today,
            extension_end_date__isnull=False,
            is_active=True,
            is_deleted=False,
        )

        applied_count = 0
        error_count   = 0

        for assignment in assignments:
            try:
                ProjectAssignmentExtension.objects.create(
                    assignment=assignment,
                    start_date=assignment.start_date,
                    end_date=assignment.end_date,
                    extension_start_date=assignment.extension_start_date,
                    extension_end_date=assignment.extension_end_date,
                )

                assignment.start_date           = assignment.extension_start_date
                assignment.end_date             = assignment.extension_end_date
                assignment.extension_start_date = None
                assignment.extension_end_date   = None
                assignment.save()

                applied_count += 1
                logger.info(f'✓ CRON Applied | assignment={assignment.id}')

            except Exception as e:
                error_count += 1
                logger.error(f'✗ CRON Failed | assignment={assignment.id} | {str(e)}')

        return {'applied': applied_count, 'errors': error_count}
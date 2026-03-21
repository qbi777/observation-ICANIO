"""
pulse_app/service/dropdown_service.py

All dropdown data fetching.
Returns plain lists of dicts or querysets — no serializers, no request/Response.
"""
from django.db.models import Value
from django.db.models.functions import Concat
from django.shortcuts import get_object_or_404

from pulse_app.model.client import Client
from pulse_app.model.currency import Currency
from pulse_app.model.department import Department
from pulse_app.model.designation_role import Designation
from pulse_app.model.organisation import Organisation
from pulse_app.model.project import Project
from pulse_app.model.project_status import ProjectStatus
from pulse_app.model.project_types import ProjectType
from pulse_app.model.region import Region
from pulse_app.model.role import Role
from pulse_app.model.user import User

from pulse_app.service.organisation_service import validate_org
from pulse_app.utils.exception_handler import AppException
from pulse_app.constants.client_codes import ClientCodes
from pulse_app.model.university import University
from pulse_app.model.degree import Degree
from pulse_app.model.industry import Industry

# ── Project types ─────────────────────────────────────────────

def get_project_type_dropdown_service(org_id):
    validate_org(org_id)
    return list(
        ProjectType.objects.filter(
            organisation_id=org_id, is_deleted=False
        ).values("id", "name")
    )


# ── Clients ───────────────────────────────────────────────────

def get_client_dropdown_service(org_id):
    validate_org(org_id)
    return list(
        Client.objects.filter(
            organization_id=org_id, is_deleted=False
        ).values("id", "name")
    )


# ── Delivery managers ─────────────────────────────────────────

def get_delivery_manager_dropdown_service(org_id):
    validate_org(org_id)
    role = Role.objects.filter(name="Delivery Manager", is_deleted=False).first()
    if not role:
        return []
    return list(
        User.objects.filter(
            role_id=role.id, organization_id=org_id, is_deleted=False
        ).annotate(
            name=Concat("first_name", Value(" "), "last_name")
        ).values("id", "name")
    )


# ── Designations ──────────────────────────────────────────────

def get_designation_dropdown_service(org_id=None):
    query_set = Designation.objects.filter(is_deleted=False)
    if org_id:
        query_set = query_set.filter(organisation_id=org_id)
    return list(query_set.values("id", "name"))


# ── Project statuses ──────────────────────────────────────────

def get_project_status_dropdown_service():
    return list(
        ProjectStatus.objects.filter(is_deleted=False).values("id", "name")
    )


# ── Projects ──────────────────────────────────────────────────

def get_project_dropdown_service(org_id, client_id):
    validate_org(org_id)
    return list(
        Project.objects.filter(
            organization_id=org_id, client_id=client_id, is_deleted=False
        ).values("id", "name")
    )


def get_org_project_dropdown_service(org_id):
    validate_org(org_id)
    return list(
        Project.objects.filter(
            organization_id=org_id, is_deleted=False
        ).values("id", "name")
    )


# ── Currencies ────────────────────────────────────────────────

def get_currency_dropdown_service():
    return list(
        Currency.objects.all().values("id", "symbol").order_by("symbol")
    )


# ── Departments + designations (returns queryset for serializer) ──

def get_departments_designations_service(org_id):
    validate_org(org_id)
    organisation = get_object_or_404(Organisation, id=org_id)
    return Department.objects.filter(
        organization=organisation, is_deleted=False
    ).order_by("name")


# ── Reporting-to (returns queryset for serializer) ────────────

def get_reporting_to_service(org_id):
    validate_org(org_id)
    organisation = get_object_or_404(Organisation, id=org_id)
    return User.objects.filter(
        organization=organisation,
        reporting_allowed=True,
        is_deleted=False,
        is_active=True,
    ).order_by("first_name")


# ── Universities ──────────────────────────────────────────────

def get_university_dropdown_service():
    return list(University.objects.all().values("id", "name").order_by("name"))


# ── Degrees ───────────────────────────────────────────────────

def get_degree_dropdown_service():
    return list(Degree.objects.all().values("id", "name").order_by("name"))


# ── Regions ───────────────────────────────────────────────────

def get_regions_dropdown_service():
    return list(
        Region.objects.filter().values("id", "name").order_by("name")
    )


# ── Roles ─────────────────────────────────────────────────────

def get_roles_dropdown_service():
    return list(
        Role.objects.filter(is_deleted=False).values("id", "name").order_by("name")
    )


# ── Tech leads (returns queryset for serializer) ──────────────

def get_tech_leads_service(org_id):
    validate_org(org_id)
    return User.objects.filter(
        personal_profile__designation__name__in=["Tech Lead", "Senior Tech Lead"],
        personal_profile__designation__is_deleted=False,
        organization_id=org_id,
        is_deleted=False,
    ).distinct()


# ── DevOps users (returns queryset for serializer) ────────────

def get_devops_users_service(org_id):
    validate_org(org_id)
    return User.objects.filter(
        personal_profile__designation__name__in=["DevOps Engineer", "Senior DevOps Engineer"],
        personal_profile__designation__is_deleted=False,
        organization_id=org_id,
        is_deleted=False,
    ).distinct()


# ── Client delivery manager ───────────────────────────────────

def get_client_delivery_manager_service(org_id, client_id):
    validate_org(org_id)
    client = (
        Client.objects.filter(
            id=client_id, organization_id=org_id,
            is_deleted=False, is_active=True,
        )
        .select_related("managed_by")
        .first()
    )
    if not client:
        raise AppException(ClientCodes.NotFound.CLIENT_NOT_FOUND)

    if not client.managed_by:
        return None

    manager = client.managed_by
    return {
        "id":    str(manager.id),
        "name":  f"{manager.first_name} {manager.last_name}".strip(),
        "email": manager.email,
    }
# ── Industries ──────────────────────────────────────────────

def get_industry_dropdown_service():
    return list(Industry.objects.all().values("id", "name").order_by("name"))
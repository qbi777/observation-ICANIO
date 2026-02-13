#pulse_app/service/dropdown_service.py
from pulse_app.model.project_types import ProjectType


def get_project_type_dropdown_service(org_id):
    """
    Fetch project types by organisation
    """
    queryset = ProjectType.objects.filter(
        is_deleted=False,
        organisation_id=org_id
    ).values('id', 'name')

    return list(queryset)


from pulse_app.model.client import Client

def get_client_dropdown_service(org_id):
    """
    Fetch client id & name for dropdown based on organisation
    """
    queryset = Client.objects.filter(
        organization_id=org_id,
        is_deleted=False
    ).values('id', 'name')

    return list(queryset)

from pulse_app.model.project_types import ProjectType
from pulse_app.model.client import Client
from pulse_app.model.role import Role
from pulse_app.model.user import User

from django.db.models import Value
from django.db.models.functions import Concat

def get_delivery_manager_dropdown_service(org_id):
    """
    Fetch delivery managers dropdown data based on organisation
    """

    # Step 1: Get Delivery Manager role ID
    role = Role.objects.filter(
        name="Delivery Manager",
        is_deleted=False
    ).first()

    if not role:
        return []

    # Step 2: Filter users by role + organisation
    users = User.objects.filter(
        role_id=role.id,
        organization_id=org_id,
        is_deleted=False
    ).annotate(name=Concat('first_name', Value(' '), 'last_name')).values('id', 'name')

    return list(users)


from pulse_app.model.designation_role import Designation


def get_designation_dropdown_service():
    """
    Fetch designation id & name for dropdown
    """
    queryset = Designation.objects.filter(is_deleted=False).values('id', 'name')
    return list(queryset)

from pulse_app.model.project import Project
from django.db import transaction


from pulse_app.model.project_status import ProjectStatus


def get_project_status_dropdown_service():
    """
    Fetch project status id & name for dropdown
    """
    queryset = ProjectStatus.objects.filter(
        is_deleted=False
    ).values('id', 'name')

    return list(queryset)


from pulse_app.model.project import Project

def get_project_dropdown_service(org_id, client_id):
    """
    Fetch projects dropdown based on organisation & client
    """

    queryset = Project.objects.filter(
        organization_id=org_id,
        client_id=client_id,
        is_deleted=False
    ).values('id', 'name')

    return list(queryset)

from pulse_app.model.currency import Currency
def get_currency_dropdown_service():
    """
    Fetch all currencies for dropdown
    Returns id and symbol
    """
    queryset = Currency.objects.all().values('id', 'symbol').order_by('symbol')
    return list(queryset)

def get_org_project_dropdown_service(org_id):
    """
    Fetch projects dropdown based on organisation & client
    """

    queryset = Project.objects.filter(
        organization_id=org_id,
        is_deleted=False
    ).values('id', 'name')

    return list(queryset)

from django.urls import path
from .auth_controller import login
from .seed_controller import seed_master_data
from .dropdown_controller import (
    get_project_type_dropdown,
    get_client_dropdown,
    get_delivery_manager_dropdown,
    get_designation_dropdown,
    get_project_status_dropdown,
    home
)
from .client_controller import create_client
from .region_controller import list_regions
from .role_controller import list_roles

from .project_controller import create_project
from pulse_app.controller.project_controller import get_project_detail
from pulse_app.controller.project_controller import update_project
from pulse_app.controller.project_controller import get_project_dropdown
from pulse_app.controller.project_controller import delete_project
from pulse_app.controller.project_controller import get_projects_hub
from pulse_app.controller.dropdown_controller import get_project_dropdown


urlpatterns = [
    #Seed Endpoint
    path("seed/master-data",seed_master_data,name="seed_master_data"),
    path("home/",home ,name="home"),
    # Login API
    path("auth/login/", login, name="login"),

    
    # ---------------- DROPDOWNS ----------------
    path(
        "org/<uuid:org_id>/project-types/dropdown/",
        get_project_type_dropdown,
        name="project-type-dropdown"
    ),

    path(
        "org/<uuid:org_id>/client/dropdown/",
        get_client_dropdown,
        name="client-dropdown"
    ),

    path(
        "org/<uuid:org_id>/delivery-managers/dropdown/",
        get_delivery_manager_dropdown,
        name="delivery-manager-dropdown"
    ),

    path(
        "designations/dropdown/",
        get_designation_dropdown,
        name="designation-dropdown"
    ),

    path(
        "project-status/dropdown/",
        get_project_status_dropdown,
        name="project-status-dropdown"
    ),

    # ---------------- PROJECT ----------------
    path(
        "org/<uuid:org_id>/client/<uuid:client_id>/users/<uuid:user_id>/projects/",
        create_project,
        name="project-create"
    ),

    path(
        "org/<uuid:org_id>/client/<uuid:client_id>/users/<uuid:user_id>/projects/<uuid:project_id>/",
        get_project_detail,
        name="project-detail"
    ),

    path(
        "org/<uuid:org_id>/client/<uuid:client_id>/users/<uuid:user_id>/projects/<uuid:project_id>/update/",
        update_project,
        name="project-update"
    ),

    path(
        "org/<uuid:org_id>/client/<uuid:client_id>/users/<uuid:user_id>/projects/dropdown",
        get_project_dropdown,
        name="project-dropdown"
    ),

    path(
        "org/<uuid:org_id>/client/<uuid:client_id>/users/<uuid:user_id>/projects/<uuid:project_id>/delete/",
        delete_project,
        name="project-delete"
    ),


    path(
        "org/<uuid:org_id>/projectsHub/",
        get_projects_hub,
        name="projects-hub"
    ),

    #path('org/<uuid:organisation_id>/projects/', get_project_dropdown, name='project-dropdown'),

    

    path('clients/', create_client, name='client-create'),
    path("regions/dropdown/", list_regions, name="region-list"),
    path('roles/dropdown/', list_roles, name='role-list'),
]
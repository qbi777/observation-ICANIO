# pulse_app/controller/base_controller.py
# REPLACE YOUR ENTIRE FILE WITH THIS — clean, no duplicates, correct imports

from django.urls import path

# ── Auth & Seeds ──────────────────────────────────────────────────────────────
from .auth_controller import login
from .sso_controller import google_sso_login
from .seed_controller import seed_master_data
from pulse_app.controller.user_controller import list_users
from .user_seed_controller import seed_delivery_managers

# ── Dropdowns ─────────────────────────────────────────────────────────────────
from .dropdown_controller import (
    get_project_type_dropdown,
    get_client_dropdown,
    get_delivery_manager_dropdown,
    get_designation_dropdown,
    get_project_status_dropdown,
    get_currency_dropdown,
    home,
)

# ── Client ────────────────────────────────────────────────────────────────────
from .client_controller import create_client
from .client_list_controller import list_clients
from .client_view_controller import view_client
from .client_update_controller import update_client
from .client_delete_controller import delete_client

# ── Region / Role ─────────────────────────────────────────────────────────────
from .region_controller import list_regions
from .role_controller import list_roles

from pulse_app.controller.user_controller import verify_activation_api, set_password_api
# ── Project ───────────────────────────────────────────────────────────────────
from .project_controller import (
    create_project,
    get_project_detail,
    update_project,
    delete_project,
    get_projects_hub,
    get_project_dropdown,
    get_org_project_dropdown,
)
from .employee_seed_controller import seed_employees
# ── Resource Allocation ───────────────────────────────────────────────────────
from .resource_allocation_controller import (
    get_project_resource_allocation_detail,
    save_resource_allocation,
    extend_resource_allocation,
)

# ── People Dropdowns ──────────────────────────────────────────────────────────
from .tech_lead_controller import tech_lead
from .devops_controller import devops_dropdown

# ── Project Reviewer ──────────────────────────────────────────────────────────
from .project_reviewer_controller import add_or_update_reviewer
from .view_project_reviewer import get_add_reviewer

# ── User / Profile ────────────────────────────────────────────────────────────
from pulse_app.controller.user_controller import (
    dept_desig,
    reporting_to,
    create_personal_profile,
    university_dropdown,
    degree_dropdown,
    create_education_profile,
)

# ── Tech Weightage Dropdown ───────────────────────────────────────────────────
from .tech_weightage_controller import (
    list_tech_weightage,
    create_tech_weightage,
    update_tech_weightage,
    delete_tech_weightage,
)

# ── Tech Execution — Master CRUD + GET ───────────────────────────────────────
from .tech_execution_master_controller import (
    create_tech_execution_master_category,
    create_tech_execution_master_metric,
    update_tech_execution_master_category,
    update_tech_execution_master_metric,
    delete_tech_execution_master_category,
    delete_tech_execution_master_metric,
    delete_tech_execution_project_review,
    get_project_tech_execution,
)

# ── Tech Execution — Review POST (no review_id) + PUT (by review_id) ─────────
from .tech_execution_project_review_controller import (
    create_or_update_tech_execution_review,
    update_tech_execution_project_review,
)

# ── Project Execution — Master CRUD ───────────────────────────────────────────
from .get_project_execution import (
    create_project_execution_category,
    update_project_execution_category,
    delete_project_execution_category,
    create_project_execution_outcome,
    update_project_execution_outcome,
    delete_project_execution_outcome,
    create_project_execution_sub_outcome,
    update_project_execution_sub_outcome,
    delete_project_execution_sub_outcome,
)

# ── Project Execution — GET + Review POST/PUT ─────────────────────────────────
from .get_project_execution import get_project_execution
from .get_project_execution import (
    create_or_update_project_execution_review,
    update_project_execution_review,
)

# ── DevOps — Master CRUD ──────────────────────────────────────────────────────
from .get_devops_execution import (
    create_devops_checklist,
    update_devops_checklist,
    delete_devops_checklist,
    delete_devops_review,
)

# ── DevOps — GET + Review POST/PUT ────────────────────────────────────────────
from .get_devops_execution import get_devops_execution
from .get_devops_execution import (
    create_or_update_devops_execution_review,
    update_devops_execution_review,
)

# ── Sync ──────────────────────────────────────────────────────────────────────
from pulse_app.controller.sync_tech_execution import sync_tech_execution
from pulse_app.controller.sync_project_execution import sync_project_execution
from pulse_app.controller.sync_devops_execution import sync_devops_execution

# ── Admin Clear + Migrate ─────────────────────────────────────────────────────
from pulse_app.controller.sync_master_delete import clear_master_data, clear_review_data
from pulse_app.controller.get_devops_execution import migrate_devops_audit_items

# ── Consolidation ─────────────────────────────────────────────────────────────
from pulse_app.controller.get_consolidation import get_project_consolidation, get_org_consolidation


#from pulse_app.controller.user_controller import create_skill_profile, get_skill_profile
from pulse_app.controller.user_controller import create_user, get_user, update_user, delete_user

# =============================================================================
# URL PATTERNS — one clean list, no duplicates
# =============================================================================
urlpatterns = [

    # ── Seed & Home ───────────────────────────────────────────────────────────
    path("seed/master-data",       seed_master_data,       name="seed_master_data"),
    path("seed/delivery-managers", seed_delivery_managers, name="seed_delivery_managers"),
    path("seed/employees",         seed_employees,         name="seed-employees"),
    path("home/",                  home,                   name="home"),

    # ── Auth ──────────────────────────────────────────────────────────────────
    path("auth/login", login, name="login"),
    path("auth/sso/google", google_sso_login, name="google-sso-login"),



    # ── Dropdowns ─────────────────────────────────────────────────────────────
    path("org/<uuid:org_id>/project-types/dropdown",     get_project_type_dropdown,     name="project-type-dropdown"),
    path("org/<uuid:org_id>/client/dropdown",            get_client_dropdown,           name="client-dropdown"),
    path("org/<uuid:org_id>/delivery-managers/dropdown", get_delivery_manager_dropdown, name="delivery-manager-dropdown"),
    path("designations/dropdown",                        get_designation_dropdown,      name="designation-dropdown"),
    path("project-status/dropdown",                      get_project_status_dropdown,   name="project-status-dropdown"),
    path("currencies/dropdown",                          get_currency_dropdown,         name="currency-dropdown"),

    # ── Client ────────────────────────────────────────────────────────────────
    path("clients",                                                             create_client, name="client-create"),
    path("org/<uuid:org_id>/clients",                                           list_clients,  name="client-list"),
    path("clients/<uuid:client_id>/view",                                       view_client,   name="client-view"),
    path("org/<uuid:org_id>/client/<uuid:client_id>/user/<uuid:user_id>/update", update_client, name="client-update"),
    path("clients/<uuid:client_id>/delete",                                     delete_client, name="client-delete"),

    # ── Region / Role ─────────────────────────────────────────────────────────
    path("regions/dropdown", list_regions, name="region-list"),
    path("roles/dropdown",   list_roles,   name="role-list"),
    path("users/list/<uuid:org_id>", list_users, name="list_users"),
    # ── Project ───────────────────────────────────────────────────────────────
    path("org/<uuid:org_id>/client/<uuid:client_id>/users/<uuid:user_id>/projects",                                  create_project,           name="project-create"),
    path("org/<uuid:org_id>/projects/<uuid:project_id>/detail",                                                       get_project_detail,        name="project-detail"),
    path("org/<uuid:org_id>/client/<uuid:client_id>/users/<uuid:user_id>/projects/<uuid:project_id>/update",          update_project,            name="project-update"),
    path("org/<uuid:org_id>/client/<uuid:client_id>/users/<uuid:user_id>/projects/<uuid:project_id>/delete",          delete_project,            name="project-delete"),
    path("org/<uuid:org_id>/client/<uuid:client_id>/projects/dropdown",                                               get_project_dropdown,      name="project-dropdown"),
    path("org/<uuid:org_id>/projectsHub",                                                                             get_projects_hub,          name="projects-hub"),
    path("org/<uuid:org_id>/projects",                                                                                get_org_project_dropdown,  name="organisation-project-dropdown"),

    # ── Resource Allocation ───────────────────────────────────────────────────
    path("org/<uuid:org_id>/projects/<uuid:project_id>/resource-allocation",                              get_project_resource_allocation_detail, name="project-resource-allocation-detail"),
    path("org/<uuid:org_id>/projects/<uuid:project_id>/users/<uuid:user_id>/resource-allocation",         save_resource_allocation,               name="save-resource-allocation"),
    path("org/<uuid:org_id>/projects/<uuid:project_id>/users/<uuid:user_id>/resource-allocation/extend",  extend_resource_allocation,             name="extend-resource-allocation"),

    # ── People Dropdowns ──────────────────────────────────────────────────────
    path("org/<uuid:org_id>/tech-lead/dropdown", tech_lead,        name="tech-lead-dropdown"),
    path("org/<uuid:org_id>/devops/dropdown",    devops_dropdown,  name="devops-dropdown"),

    # ── Project Reviewer ──────────────────────────────────────────────────────
    path("project/<uuid:project_id>/add-reviewer",       add_or_update_reviewer, name="add-reviewer"),
    path("project/<uuid:project_id>/view-add-reviewer",  get_add_reviewer,       name="get_add_reviewer"),

    # ── User / Profile ────────────────────────────────────────────────────────
    

    # ── Unified User CRUD ──────────────────────────────────────────
    path("org/<uuid:org_id>/user/create",                create_user,   name="create_user"),
    path("org/<uuid:org_id>/user/<uuid:user_id>/get", get_user,      name="get_user"),
    path("org/<uuid:org_id>/user/<uuid:user_id>/update", update_user,   name="update_user"),   # PUT
    path("org/<uuid:org_id>/user/<uuid:user_id>/delete", delete_user,   name="delete_user"),   # DELETE

    path("org/<uuid:org_id>/departments-designations/dropdown", dept_desig,               name="departments_designations_dropdown"),
    path("org/<uuid:org_id>/reporting-to/dropdown",             reporting_to,             name="reporting_to_dropdown"),
    path("org/<uuid:org_id>/personal-profile",                  create_personal_profile,  name="create_personal_profile"),
    path("universities/dropdown",                               university_dropdown,      name="university-dropdown"),
    path("degrees/dropdown",                                    degree_dropdown,          name="degree-dropdown"),
    path("org/<org_id>/educational-profile",                    create_education_profile, name="educational_profile"),
    
    #path("org/<uuid:org_id>/skill-profile",              create_skill_profile, name="create_skill_profile"),
    #path("org/<uuid:org_id>/skill-profile/<uuid:user_id>", get_skill_profile,   name="get_skill_profile"),

    # ── Tech Weightage Dropdown ───────────────────────────────────────────────
    path("org/<uuid:org_id>/tech-weightage",                                                  list_tech_weightage,   name="list-tech-weightage"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/tech-weightage",                             create_tech_weightage, name="create-tech-weightage"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/tech-weightage/<uuid:weightage_id>",         update_tech_weightage, name="update-tech-weightage"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/tech-weightage/<uuid:weightage_id>/delete",  delete_tech_weightage, name="delete-tech-weightage"),

    # ── Tech Execution — Master CRUD ──────────────────────────────────────────
    path("org/<uuid:org_id>/users/<uuid:user_id>/create-tech-execution-master-category",                     create_tech_execution_master_category, name="create-tech-execution-master-category"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/create-tech-execution-master-metric",                       create_tech_execution_master_metric,   name="create-tech-execution-master-metric"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/tech-execution-master-category/<uuid:category_id>",         update_tech_execution_master_category, name="update-tech-execution-master-category"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/tech-execution-master-metric/<uuid:metric_id>",             update_tech_execution_master_metric,   name="update-tech-execution-master-metric"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/tech-execution-master-category/<uuid:category_id>/delete",  delete_tech_execution_master_category, name="delete-tech-execution-master-category"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/tech-execution-master-metric/<uuid:metric_id>/delete",      delete_tech_execution_master_metric,   name="delete-tech-execution-master-metric"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/tech-execution-project-review/<uuid:review_id>/delete",     delete_tech_execution_project_review,  name="delete-tech-execution-project-review"),

    # ── Tech Execution — GET & Review ─────────────────────────────────────────
    path("org/<uuid:org_id>/projects/<uuid:project_id>/tech-execution",
         get_project_tech_execution, name="get-project-tech-execution"),

    # POST — no review_id, works for NEW and EXISTING projects
    path("org/<uuid:org_id>/users/<uuid:user_id>/projects/<uuid:project_id>/tech-execution-review",
         create_or_update_tech_execution_review, name="create-or-update-tech-execution-review"),

    # PUT — use once review_id is known from POST response
    path("org/<uuid:org_id>/users/<uuid:user_id>/tech-execution-project-review/<uuid:review_id>",
         update_tech_execution_project_review, name="update-tech-execution-project-review"),

    # ── Project Execution — Master CRUD ───────────────────────────────────────
    path("org/<uuid:org_id>/users/<uuid:user_id>/create-project-execution-category",                                  create_project_execution_category,    name="create-project-execution-category"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/create-project-execution-outcome",                                   create_project_execution_outcome,     name="create-project-execution-outcome"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/create-project-execution-sub-outcome",                               create_project_execution_sub_outcome, name="create-project-execution-sub-outcome"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/project-execution-category/<uuid:category_id>",                      update_project_execution_category,    name="update-project-execution-category"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/project-execution-outcome/<uuid:outcome_id>",                        update_project_execution_outcome,     name="update-project-execution-outcome"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/project-execution-sub-outcome/<uuid:sub_outcome_id>",                update_project_execution_sub_outcome, name="update-project-execution-sub-outcome"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/project-execution-category/<uuid:category_id>/delete",               delete_project_execution_category,    name="delete-project-execution-category"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/project-execution-outcome/<uuid:outcome_id>/delete",                 delete_project_execution_outcome,     name="delete-project-execution-outcome"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/project-execution-sub-outcome/<uuid:sub_outcome_id>/delete",         delete_project_execution_sub_outcome, name="delete-project-execution-sub-outcome"),

    # ── Project Execution — GET & Review ──────────────────────────────────────
    path("org/<uuid:org_id>/projects/<uuid:project_id>/project-execution",
         get_project_execution, name="get-project-execution"),

    # POST — no review_id, works for NEW and EXISTING projects
    path("org/<uuid:org_id>/users/<uuid:user_id>/projects/<uuid:project_id>/project-execution-review",
         create_or_update_project_execution_review, name="create-or-update-project-execution-review"),

    # PUT — use once review_id is known from POST response
    path("org/<uuid:org_id>/users/<uuid:user_id>/project-execution-review/<uuid:review_id>",
         update_project_execution_review, name="update-project-execution-review"),

    # ── DevOps — Master CRUD ──────────────────────────────────────────────────
    path("org/<uuid:org_id>/users/<uuid:user_id>/create-devops-checklist",                         create_devops_checklist, name="create-devops-checklist"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/devops-checklist/<uuid:checklist_id>",            update_devops_checklist, name="update-devops-checklist"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/devops-checklist/<uuid:checklist_id>/delete",     delete_devops_checklist, name="delete-devops-checklist"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/devops-execution-review/<uuid:review_id>/delete", delete_devops_review,    name="delete-devops-review"),

    # ── DevOps — GET & Review ─────────────────────────────────────────────────
    path("org/<uuid:org_id>/projects/<uuid:project_id>/devops-execution",
         get_devops_execution, name="get-devops-execution"),

    # POST — no review_id, works for NEW and EXISTING projects
    path("org/<uuid:org_id>/users/<uuid:user_id>/projects/<uuid:project_id>/devops-execution-review",
         create_or_update_devops_execution_review, name="create-or-update-devops-execution-review"),

    # PUT — use once review_id is known from POST response
    path("org/<uuid:org_id>/users/<uuid:user_id>/devops-execution-review/<uuid:review_id>",
         update_devops_execution_review, name="update-devops-execution-review"),

    # ── Sync ──────────────────────────────────────────────────────────────────
    path("sync/tech-execution",    sync_tech_execution,    name="sync-tech-execution"),
    path("sync/project-execution", sync_project_execution, name="sync-project-execution"),
    path("sync/devops-execution",  sync_devops_execution,  name="sync-devops-execution"),

    # ── Admin ─────────────────────────────────────────────────────────────────
    path("admin/clear-master-data",          clear_master_data,           name="clear-master-data"),
    path("admin/clear-review-data",          clear_review_data,           name="clear-review-data"),
    path("admin/migrate-devops-audit-items", migrate_devops_audit_items,  name="migrate-devops-audit-items"),

    # ── Consolidation ─────────────────────────────────────────────────────────
    path("org/<uuid:org_id>/projects/<uuid:project_id>/consolidation", get_project_consolidation, name="get-project-consolidation"),
    path("auth/verify-activation", verify_activation_api, name="verify-activation"),
    path("auth/set-password", set_password_api, name="set-password"),



    path("org/<uuid:org_id>/consolidation",                            get_org_consolidation,     name="get-org-consolidation"),
]
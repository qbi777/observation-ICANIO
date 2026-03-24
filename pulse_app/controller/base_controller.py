# pulse_app/controller/base_controller.py

from django.urls import path

# ── Auth & Seeds ──────────────────────────────────────────────────────────────
from .auth_controller import (
    login,
    google_sso_login,
    verify_otp_api,
    forgot_password_api,
    resend_otp_api,
    reset_password_api,
    refresh_token,
)
from pulse_app.service.seed import seed_master_data

from pulse_app.controller.user_controller import seed_delivery_managers, seed_employees
from pulse_app.controller.resource_allocation_controller import (
    get_project_resource_allocation_detail,
    save_resource_allocation,
    extend_resource_allocation,
)
from pulse_app.controller.user_controller import seed_delivery_managers, seed_employees,set_password_api as user_set_password_api

# ── Dropdowns ─────────────────────────────────────────────────────────────────
from .dropdown_controller import (
    get_project_type_dropdown,
    get_client_dropdown,
    get_delivery_manager_dropdown,
    get_designation_dropdown,
    get_project_status_dropdown,
    get_currency_dropdown,
    home,
    dept_desig,
    reporting_to,
    university_dropdown,
    degree_dropdown,
    get_client_delivery_manager,
    list_regions,
    list_roles,
    tech_lead,
    devops_dropdown,
    create_billing_type,
    billing_type_detail,
    get_billing_type_dropdown
)

# ── Asset ────────────────────────────────────────────────────────────────────
from pulse_app.controller.asset_controller import (
    # Asset
    create_asset,
    list_assets,
    view_asset,
    update_asset,
    delete_asset,

    # Configuration
    create_configuration,
    list_configurations,
    view_configuration,
    update_configuration,
    delete_configuration,

    # AssetItem
    list_asset_items,
    view_asset_item,
    update_asset_item,
    delete_asset_item,
    view_lifecycle_history,

    # Assigning
    assign_asset,
    list_assignments,
    view_assignment,
    update_assignment,
    delete_assignment,

    #category
    category_list_create,
    category_detail
)
# ── Client ────────────────────────────────────────────────────────────────────
from .client_controller import (
    create_client,
    list_clients,
    view_client,
    update_client,
    delete_client,
)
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
    add_or_update_reviewer,
    get_add_reviewer,
    get_project_consolidation,
    get_org_consolidation,
)
from pulse_app.controller.project_execution_controller import (
    get_project_execution,
    create_or_update_project_execution_review,
    update_project_execution_review,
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
# ── Tech Weightage ────────────────────────────────────────────────────────────
from .tech_weightage_controller import (
    list_tech_weightage,
    create_tech_weightage,
    update_tech_weightage,
    delete_tech_weightage,
)
# ── Tech Execution ────────────────────────────────────────────────────────────
from .tech_execution_controller import (
    create_tech_execution_master_category,
    create_tech_execution_master_metric,
    update_tech_execution_master_category,
    update_tech_execution_master_metric,
    delete_tech_execution_master_category,
    delete_tech_execution_master_metric,
    delete_tech_execution_project_review,
    get_project_tech_execution,
    create_or_update_tech_execution_review,
    update_tech_execution_project_review,
)
# ── DevOps ────────────────────────────────────────────────────────────────────
from .devops_controller import (
    devops_dropdown,
    get_devops_execution,
    create_devops_checklist,
    update_devops_checklist,
    delete_devops_checklist,
    delete_devops_review,
    create_or_update_devops_execution_review,
    update_devops_execution_review,
    migrate_devops_audit_items,
)
# ── Seed / Sync / Admin ───────────────────────────────────────────────────────
from pulse_app.service.seed import (
    sync_tech_execution,
    sync_project_execution,
    sync_devops_execution,
    clear_master_data,
    clear_review_data,
)
# ── Organisation ──────────────────────────────────────────────────────────────
# imports
from .organisation_controller import organisations, org_detail

from .organisation_controller import (
    get_organisation,
    update_organisation,
    list_organisations,
)
# ── User CRUD ─────────────────────────────────────────────────────────────────
from pulse_app.controller.user_controller import create_user, user_detail, list_users

# ── Resource Requests ─────────────────────────────────────────────────────────
from pulse_app.controller.resource_request_controller import (
    list_employees,
    get_dm_team,
    create_resource_request,
    list_incoming_requests,
    list_outgoing_requests,
    list_all_requests,
    update_resource_request,
    cancel_resource_request,
    dm_direct_allocation,
)

# =============================================================================
# URL PATTERNS
# REST principle: URLs identify resources. HTTP method expresses the action.
# No verbs (create / update / delete / get / list / view) in URL segments.
# =============================================================================
urlpatterns = [

    # ── Seed & Home ───────────────────────────────────────────────────────────
    path("seed/master-data",       seed_master_data,       name="seed-master-data"),
    path("seed/delivery-managers", seed_delivery_managers, name="seed-delivery-managers"),
    path("seed/employees",         seed_employees,         name="seed-employees"),
    path("home/",                  home,                   name="home"),

    # ── Auth ──────────────────────────────────────────────────────────────────
    path("auth/login",              login,                 name="auth-login"),
    path("auth/sso/google",         google_sso_login,      name="auth-sso-google"),
    path("auth/activation/verify",  verify_activation_api, name="auth-activation-verify"),
    path("auth/password",           set_password_api,      name="auth-password"),
    path("auth/forgot-password",    forgot_password_api,   name="auth-forgot-password"),
    path("auth/resend-otp",         resend_otp_api,        name="auth-resend-otp"),
    path("auth/verify-otp",         verify_otp_api,        name="auth-verify-otp"),
    path("auth/reset-password",     reset_password_api,    name="auth-reset-password"),
    path("auth/refresh-token",      refresh_token,         name="auth-refresh-token"),

    # ── Organisation ──────────────────────────────────────────────────────────────
    # GET  /organisations        → list all
    # POST /organisations        → create new
    # GET, PUT, DELETE  /org/:id              → single detail
    path("organisations",         organisations, name="org-list"),
    path("org/<uuid:org_id>",     org_detail,    name="org-detail"),

    # ── Dropdowns ─────────────────────────────────────────────────────────────
    path("org/<uuid:org_id>/project-types/dropdown",      get_project_type_dropdown,     name="project-type-dropdown"),
    path("org/<uuid:org_id>/clients/dropdown",            get_client_dropdown,           name="client-dropdown"),
    path("org/<uuid:org_id>/delivery-managers/dropdown",  get_delivery_manager_dropdown, name="delivery-manager-dropdown"),
    path("designations/dropdown",                         get_designation_dropdown,      name="designation-dropdown"),
    path("project-statuses/dropdown",                     get_project_status_dropdown,   name="project-status-dropdown"),
    path("currencies/dropdown",                           get_currency_dropdown,         name="currency-dropdown"),
    path("regions/dropdown",                              list_regions,                  name="region-dropdown"),
    path("roles/dropdown",                                list_roles,                    name="role-dropdown"),
    path("universities/dropdown",                         university_dropdown,           name="university-dropdown"),
    path("degrees/dropdown",                              degree_dropdown,               name="degree-dropdown"),
    path("org/<uuid:org_id>/departments-designations/dropdown", dept_desig,             name="dept-desig-dropdown"),
    path("org/<uuid:org_id>/reporting-to/dropdown",             reporting_to,           name="reporting-to-dropdown"),
    path("org/<uuid:org_id>/tech-leads/dropdown",               tech_lead,              name="tech-lead-dropdown"),
    path("org/<uuid:org_id>/devops-members/dropdown",           devops_dropdown,        name="devops-dropdown"),
    
    path("org/<uuid:org_id>/users/<uuid:user_id>/billing-type", create_billing_type),
    path("org/<uuid:org_id>/users/<uuid:user_id>/billing-type/<uuid:billing_type_id>", billing_type_detail),
    path("org/<uuid:org_id>/users/<uuid:user_id>/billing-type/<uuid:billing_type_id>", billing_type_detail),
    path("org/<uuid:org_id>/users/<uuid:user_id>/billing-type/dropdown", get_billing_type_dropdown),



    # ── Client ────────────────────────────────────────────────────────────────
    # POST   /clients                → create_client
    # POST   /org/:id/clients        → list_clients  (POST because of filter body)
    # GET    /clients/:id            → view_client
    # PUT    /org/:id/clients/:id/users/:id  → update_client
    # DELETE /clients/:id            → delete_client
    path("clients",                                                                    create_client, name="client-create"),
    path("org/<uuid:org_id>/clients",                                                  list_clients,  name="client-list"),
    path("clients/<uuid:client_id>",                                                   view_client,   name="client-detail"),
    path("org/<uuid:org_id>/clients/<uuid:client_id>/users/<uuid:user_id>",            update_client, name="client-update"),
    path("client/<uuid:client_id>",                                                   delete_client, name="client-delete"),

    # ── Users ─────────────────────────────────────────────────────────────────
    # POST   /org/:id/users          → create_user
    # GET, PUT, DELETE    /org/:id/users/:id      → user_detail
    # POST    /users/:org_id          → list_users
    path("org/<uuid:org_id>/users",                  create_user,  name="user-create"),
    path("org/<uuid:org_id>/users/<uuid:user_id>",   user_detail,  name="user-detail"),
    path("users/<uuid:org_id>",                      list_users,   name="user-list"),

    # ── Project ───────────────────────────────────────────────────────────────
    # POST   /org/:id/clients/:id/users/:id/projects          → create_project
    # GET    /org/:id/projects/:id                            → get_project_detail
    # PUT    /org/:id/clients/:id/users/:id/projects/:id      → update_project
    # DELETE /org/:id/clients/:id/users/:id/projects/:id      → delete_project
    # GET    /org/:id/clients/:id/projects/dropdown           → get_project_dropdown
    # POST   /org/:id/projects/hub                            → get_projects_hub
    # GET    /org/:id/projects                                → get_org_project_dropdown
    # GET   /org/:id/client/:id/delivery-manager              → get_client_delivery_manager
    path("org/<uuid:org_id>/clients/<uuid:client_id>/users/<uuid:user_id>/projects",                              create_project,          name="project-create"),
    path("org/<uuid:org_id>/projects/<uuid:project_id>",                                                           get_project_detail,       name="project-detail"),
    path("org/<uuid:org_id>/clients/<uuid:client_id>/users/<uuid:user_id>/projects/<uuid:project_id>",             update_project,          name="project-update"),
    path("org/<uuid:org_id>/clients/<uuid:client_id>/users/<uuid:user_id>/project/<uuid:project_id>",             delete_project,          name="project-delete"),
    path("org/<uuid:org_id>/clients/<uuid:client_id>/projects/dropdown",                                           get_project_dropdown,    name="project-dropdown"),
    path("org/<uuid:org_id>/projects/hub",                                                                         get_projects_hub,        name="projects-hub"),
    path("org/<uuid:org_id>/projects",                                                                             get_org_project_dropdown,name="org-projects"),
    path("org/<uuid:org_id>/client/<uuid:client_id>/delivery-manager", get_client_delivery_manager, name="client-delivery-manager"),

    # ── Project Reviewer ──────────────────────────────────────────────────────
    # POST   /projects/:id/reviewer  → add_or_update_reviewer
    # GET    /projects/:id/reviewer  → get_add_reviewer
    path("projects/<uuid:project_id>/reviewer",  add_or_update_reviewer, name="project-reviewer"),
    path("projects/<uuid:project_id>/reviewers",  get_add_reviewer, name="project-reviewer-detail"),

    # ── Resource Allocation ───────────────────────────────────────────────────
    # GET    /org/:id/projects/:id/resource-allocations                → detail
    # POST   /org/:id/projects/:id/users/:id/resource-allocations      → save (bulk)
    # PATCH  /org/:id/projects/:id/users/:id/resource-allocations      → extend
    path("org/<uuid:org_id>/projects/<uuid:project_id>/resource-allocations",get_project_resource_allocation_detail, name="resource-allocation-detail"),
    path("org/<uuid:org_id>/projects/<uuid:project_id>/users/<uuid:user_id>/resource-allocations",save_resource_allocation, name="resource-allocation-save"),
    path("org/<uuid:org_id>/projects/<uuid:project_id>/users/<uuid:user_id>/resource-allocations",extend_resource_allocation, name="resource-allocation-extend"),

    # ── Tech Weightage ────────────────────────────────────────────────────────
    # GET    /org/:id/tech-weightage                          → list
    # POST   /org/:id/users/:id/tech-weightage                → create
    # PUT    /org/:id/users/:id/tech-weightage/:id            → update
    # DELETE /org/:id/users/:id/tech-weightage/:id            → delete
    path("org/<uuid:org_id>/tech-weightage",                                                 list_tech_weightage,   name="tech-weightage-list"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/tech-weightage",                            create_tech_weightage, name="tech-weightage-create"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/tech-weightage/<uuid:weightage_id>",        update_tech_weightage, name="tech-weightage-detail"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/tech-weightage/<uuid:weightage_id>",        delete_tech_weightage, name="tech-weightage-delete"),

    # ── Tech Execution — Master ───────────────────────────────────────────────
    # POST   .../tech-execution/categories               → create category
    # PUT    .../tech-execution/categories/:id           → update category
    # DELETE .../tech-execution/categories/:id           → delete category
    # POST   .../tech-execution/metrics                  → create metric
    # PUT    .../tech-execution/metrics/:id              → update metric
    # DELETE .../tech-execution/metrics/:id              → delete metric
    # DELETE .../tech-execution/reviews/:id              → delete review
    path("org/<uuid:org_id>/users/<uuid:user_id>/tech-execution/categories",                         create_tech_execution_master_category, name="tech-execution-category-create"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/tech-execution/categories/<uuid:category_id>",      update_tech_execution_master_category, name="tech-execution-category-detail"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/tech-execution/categorie/<uuid:category_id>",      delete_tech_execution_master_category, name="tech-execution-category-delete"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/tech-execution/metrics",                            create_tech_execution_master_metric,   name="tech-execution-metric-create"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/tech-execution/metrics/<uuid:metric_id>",           update_tech_execution_master_metric,   name="tech-execution-metric-detail"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/tech-execution/metric/<uuid:metric_id>",           delete_tech_execution_master_metric,   name="tech-execution-metric-delete"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/tech-execution/reviews/<uuid:review_id>",           delete_tech_execution_project_review,  name="tech-execution-review-delete"),

    # ── Tech Execution — Reviews ──────────────────────────────────────────────
    # GET    /org/:id/projects/:id/tech-execution                     → get
    # POST   /org/:id/users/:id/projects/:id/tech-execution/reviews   → create/update
    # PUT    /org/:id/users/:id/tech-execution/reviews/:id            → update by id
    path("org/<uuid:org_id>/projects/<uuid:project_id>/tech-execution",
         get_project_tech_execution, name="tech-execution-detail"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/projects/<uuid:project_id>/tech-execution/reviews",
         create_or_update_tech_execution_review, name="tech-execution-review-create"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/tech-execution/reviews/<uuid:review_id>",
         update_tech_execution_project_review, name="tech-execution-review-detail"),

    # ── Project Execution — Master ────────────────────────────────────────────
    # POST/PUT/DELETE  .../project-execution/categories[/:id]
    # POST/PUT/DELETE  .../project-execution/outcomes[/:id]
    # POST/PUT/DELETE  .../project-execution/sub-outcomes[/:id]
    path("org/<uuid:org_id>/users/<uuid:user_id>/project-execution/categories",                              create_project_execution_category,    name="pe-category-create"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/project-execution/categories/<uuid:category_id>",           update_project_execution_category,    name="pe-category-detail"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/project-execution/categorie/<uuid:category_id>",           delete_project_execution_category,    name="pe-category-delete"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/project-execution/outcomes",                                create_project_execution_outcome,     name="pe-outcome-create"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/project-execution/outcomes/<uuid:outcome_id>",              update_project_execution_outcome,     name="pe-outcome-detail"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/project-execution/outcome/<uuid:outcome_id>",              delete_project_execution_outcome,     name="pe-outcome-delete"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/project-execution/sub-outcomes",                            create_project_execution_sub_outcome, name="pe-sub-outcome-create"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/project-execution/sub-outcomes/<uuid:sub_outcome_id>",      update_project_execution_sub_outcome, name="pe-sub-outcome-detail"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/project-execution/sub-outcome/<uuid:sub_outcome_id>",      delete_project_execution_sub_outcome, name="pe-sub-outcome-delete"),

    # ── Project Execution — Reviews ───────────────────────────────────────────
    # GET    /org/:id/projects/:id/project-execution                  → get
    # POST   /org/:id/users/:id/projects/:id/project-execution/reviews → create/update
    # PUT    /org/:id/users/:id/project-execution/reviews/:id          → update by id
    path("org/<uuid:org_id>/projects/<uuid:project_id>/project-execution",
         get_project_execution, name="pe-detail"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/projects/<uuid:project_id>/project-execution/reviews",
         create_or_update_project_execution_review, name="pe-review-create"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/project-execution/reviews/<uuid:review_id>",
         update_project_execution_review, name="pe-review-detail"),

    # ── DevOps — Master ───────────────────────────────────────────────────────
    # POST/PUT/DELETE  .../devops/checklists[/:id]
    # DELETE           .../devops/reviews/:id
    path("org/<uuid:org_id>/users/<uuid:user_id>/devops/checklists",                          create_devops_checklist, name="devops-checklist-create"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/devops/checklists/<uuid:checklist_id>",      update_devops_checklist, name="devops-checklist-detail"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/devops/checklist/<uuid:checklist_id>",      delete_devops_checklist, name="devops-checklist-delete"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/devops/reviews/<uuid:review_id>",            delete_devops_review,    name="devops-review-delete"),

    # ── DevOps — Reviews ──────────────────────────────────────────────────────
    # GET    /org/:id/projects/:id/devops-execution                   → get
    # POST   /org/:id/users/:id/projects/:id/devops-execution/reviews → create/update
    # PUT    /org/:id/users/:id/devops-execution/reviews/:id          → update by id
    path("org/<uuid:org_id>/projects/<uuid:project_id>/devops-execution",
         get_devops_execution, name="devops-execution-detail"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/projects/<uuid:project_id>/devops-execution/reviews",
         create_or_update_devops_execution_review, name="devops-review-create"),
    path("org/<uuid:org_id>/users/<uuid:user_id>/devops-execution/reviews/<uuid:review_id>",
         update_devops_execution_review, name="devops-review-detail"),

    # ── Consolidation ─────────────────────────────────────────────────────────
    path("org/<uuid:org_id>/projects/<uuid:project_id>/consolidation", get_project_consolidation, name="project-consolidation"),
    path("org/<uuid:org_id>/consolidation",                            get_org_consolidation,     name="org-consolidation"),

    # ── Seed (CSV sync) ───────────────────────────────────────────────────────
    path("seed/tech-execution",    sync_tech_execution,    name="seed-tech-execution"),
    path("seed/project-execution", sync_project_execution, name="seed-project-execution"),
    path("seed/devops-execution",  sync_devops_execution,  name="seed-devops-execution"),

    # ── Admin ─────────────────────────────────────────────────────────────────
    path("admin/master-data",          clear_master_data,          name="admin-master-data"),
    path("admin/review-data",          clear_review_data,          name="admin-review-data"),
    path("admin/devops-audit-items",   migrate_devops_audit_items, name="admin-devops-audit-items"),



    # ── Resource Requests ─────────────────────────────────────────────────────
    # Sub-paths (employees, incoming, outgoing, direct-allocation) MUST
    # appear before the generic <uuid:request_id> patterns.
    path("org/<uuid:org_id>/resource-requests/employees",
         list_employees,          name="rr-employees"),
    path("org/<uuid:org_id>/delivery-managers/<uuid:dm_id>/team",
         get_dm_team,             name="rr-dm-team"),
    path("org/<uuid:org_id>/resource-requests/incoming",
         list_incoming_requests,  name="rr-incoming"),
    path("org/<uuid:org_id>/resource-requests/outgoing",
         list_outgoing_requests,  name="rr-outgoing"),
    path("org/<uuid:org_id>/resource-requests/direct-allocation",
         dm_direct_allocation,    name="rr-direct-allocation"),
    path("org/<uuid:org_id>/resource-requests",
         create_resource_request, name="rr-create-or-list"),
    path("org/<uuid:org_id>/resource-requests/<uuid:request_id>",
         update_resource_request, name="rr-update"),
    path("org/<uuid:org_id>/resource-requests/<uuid:request_id>",
         cancel_resource_request, name="rr-cancel"),

    # ── Asset ─────────────────────────────────────────────
    # POST   /org/:id/assets              → create_asset
    # GET    /org/:id/assets/:id          → view_asset
    # PUT    /org/:id/assets/:id          → update_asset
    # DELETE /org/:id/assets/:id          → delete_asset
    # GET    /assets/:org_id              → list_assets
    path("org/<uuid:org_id>/assets", create_asset, name="asset-create"),
    path("org/<uuid:org_id>/assets/<int:asset_id>", view_asset, name="asset-detail"),
    path("org/<uuid:org_id>/assets/<int:asset_id>", update_asset, name="asset-update"),
    path("org/<uuid:org_id>/assets/<int:asset_id>", delete_asset, name="asset-delete"),
    path("assets/<uuid:org_id>", list_assets, name="asset-list"),
   
    # ── Configuration ─────────────────────────────────────
    path("org/<uuid:org_id>/configurations", create_configuration, name="config-create"),
    path("org/<uuid:org_id>/configurations/<int:config_id>", view_configuration, name="config-detail"),
    path("org/<uuid:org_id>/configurations/<int:config_id>", update_configuration, name="config-update"),
    path("org/<uuid:org_id>/configurations/<int:config_id>", delete_configuration, name="config-delete"),
    path("configurations/<uuid:org_id>", list_configurations, name="config-list"),
    
    # ── AssetItem ─────────────────────────────────────────
    path("org/<uuid:org_id>/asset-items", list_asset_items, name="asset-item-list"),
    path("org/<uuid:org_id>/asset-items/<str:asset_item_id>", view_asset_item, name="asset-item-detail"),
    path("org/<uuid:org_id>/asset-items/<str:asset_item_id>", update_asset_item, name="asset-item-update"),
    path("org/<uuid:org_id>/asset-items/<str:asset_item_id>", delete_asset_item, name="asset-item-delete"),
    path("org/<uuid:org_id>/asset-items/<str:asset_item_id>/history", view_lifecycle_history, name="asset-item-history"),
    
    # ── Assigning ─────────────────────────────────────────
    path("org/<uuid:org_id>/assignments", assign_asset, name="assign-create"),
    path("org/<uuid:org_id>/assignments/<int:assignment_id>", view_assignment, name="assign-detail"),
    path("org/<uuid:org_id>/assignments/<int:assignment_id>", update_assignment, name="assign-update"),
    path("org/<uuid:org_id>/assignments/<int:assignment_id>", delete_assignment, name="assign-delete"),
    path("assignments/<uuid:org_id>", list_assignments, name="assign-list"),
    
    # ── AssetCategory ─────────────────────────────────────
    path("org/<uuid:org_id>/categories",category_list_create,name="category-list-create"),
    path("org/<uuid:org_id>/categories/<int:category_id>",category_detail,name="category-detail"),
]


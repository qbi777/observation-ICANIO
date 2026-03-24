# pulse_app/utils/document_permissions.py
"""
Role-based permission checks for SOW document endpoints.

Permission Matrix:
─────────────────────────────────────────────────────
Role              │ Client SOW          │ Project SOW
─────────────────────────────────────────────────────
Admin             │ upload / download / │ upload / download /
                  │ update / delete /   │ update / delete /
                  │ view / versions     │ view / versions
─────────────────────────────────────────────────────
Sales             │ upload / download / │ upload / download /
                  │ update / delete /   │ update / delete /
                  │ view / versions     │ view / versions
─────────────────────────────────────────────────────
Finance           │ upload / download / │ upload / download /
                  │ update / delete /   │ update / delete /
                  │ view / versions     │ view / versions
─────────────────────────────────────────────────────
Employee          │ ✗                   │ ✗
Intern            │ ✗                   │ ✗
HR                │ ✗                   │ ✗
Delivery Manager  │ ✗                   │ ✗
─────────────────────────────────────────────────────
"""

ROLE_ADMIN   = "admin"
ROLE_FINANCE = "finance"
ROLE_SALES   = "sales"


def _role(user) -> str:
    """Return lowercase role name."""
    return (
        user.role.name.strip().lower()
        if user and user.role and user.role.name
        else ""
    )


# ── Role checks ───────────────────────────────────────────────────────────────

def is_admin(user) -> bool:
    return _role(user) == ROLE_ADMIN


def is_sales_or_finance(user) -> bool:
    return _role(user) in (ROLE_SALES, ROLE_FINANCE)


def has_sow_access(user) -> bool:
    """Admin, Sales, Finance have full SOW access."""
    return is_admin(user) or is_sales_or_finance(user)


# ── Client SOW permissions ────────────────────────────────────────────────────

def can_upload_client_sow(user) -> bool:
    return has_sow_access(user)


def can_view_client_sow(user) -> bool:
    return has_sow_access(user)


def can_download_client_sow(user) -> bool:
    return has_sow_access(user)


def can_update_client_sow(user) -> bool:
    return has_sow_access(user)


def can_delete_client_sow(user) -> bool:
    return has_sow_access(user)


def can_view_client_sow_versions(user) -> bool:
    return has_sow_access(user)


# ── Project SOW permissions ───────────────────────────────────────────────────

def can_upload_project_sow(user) -> bool:
    return has_sow_access(user)


def can_view_project_sow(user) -> bool:
    return has_sow_access(user)


def can_download_project_sow(user) -> bool:
    return has_sow_access(user)


def can_update_project_sow(user) -> bool:
    return has_sow_access(user)


def can_delete_project_sow(user) -> bool:
    return has_sow_access(user)


def can_view_project_sow_versions(user) -> bool:
    return has_sow_access(user)
# pulse_app/utils/document_permissions.py
"""
Role-based permission checks for document endpoints.

Permission Matrix:
─────────────────────────────────────────────────────────────────────────────
Role              │ Educational Certs         │ Client SOW    │ Project SOW
─────────────────────────────────────────────────────────────────────────────
User (Employee/   │ upload / delete / update  │     ✗         │     ✗
Intern/etc.)      │ view / download           │               │
                  │ (own documents only)      │               │
─────────────────────────────────────────────────────────────────────────────
Sales / Finance   │     ✗                     │ upload /      │ upload /
                  │                           │ download /    │ download /
                  │                           │ delete        │ delete
─────────────────────────────────────────────────────────────────────────────
Admin             │ upload / delete / update  │ upload /      │ upload /
                  │ view / download / modify  │ delete /      │ delete /
                  │ (ALL users)               │ update /      │ update /
                  │                           │ view /        │ view /
                  │                           │ download /    │ download /
                  │                           │ modify        │ modify
─────────────────────────────────────────────────────────────────────────────
"""

from pulse_app.model.document import Document

ROLE_ADMIN   = "admin"
ROLE_FINANCE = "finance"
ROLE_SALES   = "sales"


def _role(user) -> str:
    """Return lowercase role name."""
    if user and user.role and user.role.name:
        return user.role.name.strip().lower()
    return ""


# ── Role checks ───────────────────────────────────────────────────────────────

def is_admin(user) -> bool:
    return _role(user) == ROLE_ADMIN

def is_finance(user) -> bool:
    return _role(user) == ROLE_FINANCE

def is_sales(user) -> bool:
    return _role(user) == ROLE_SALES

def is_sales_or_finance(user) -> bool:
    return is_sales(user) or is_finance(user)


# ── Educational Certificate permissions ───────────────────────────────────────
# Any logged-in user can manage THEIR OWN certs
# Admin can manage ALL users' certs

def can_upload_edu(user) -> bool:
    return True  # any authenticated user

def can_view_edu(user) -> bool:
    return True  # any authenticated user (own only enforced in controller)

def can_download_edu(user) -> bool:
    return True  # any authenticated user (own only enforced in controller)

def can_update_edu(user) -> bool:
    return True  # any authenticated user (own only enforced in controller)

def can_delete_edu(user) -> bool:
    return True  # any authenticated user (own only enforced in controller)


# ── Client SOW permissions ────────────────────────────────────────────────────
# Sales/Finance: upload, download, delete
# Admin: upload, download, delete, update, view, modify

def can_upload_client_sow(user) -> bool:
    return is_admin(user) or is_sales_or_finance(user)

def can_view_client_sow(user) -> bool:
    return is_admin(user) or is_sales_or_finance(user)

def can_download_client_sow(user) -> bool:
    return is_admin(user) or is_sales_or_finance(user)

def can_update_client_sow(user) -> bool:
    """Update = upload new version. Admin only can modify existing."""
    return is_admin(user) or is_sales_or_finance(user)

def can_delete_client_sow(user) -> bool:
    return is_admin(user) or is_sales_or_finance(user)

def can_view_client_sow_versions(user) -> bool:
    """Version history — Admin and Sales/Finance."""
    return is_admin(user) or is_sales_or_finance(user)


# ── Project SOW permissions ───────────────────────────────────────────────────
# Sales/Finance: upload, download, delete
# Admin: upload, download, delete, update, view, modify

def can_upload_project_sow(user) -> bool:
    return is_admin(user) or is_sales_or_finance(user)

def can_view_project_sow(user) -> bool:
    return is_admin(user) or is_sales_or_finance(user)

def can_download_project_sow(user) -> bool:
    return is_admin(user) or is_sales_or_finance(user)

def can_update_project_sow(user) -> bool:
    return is_admin(user) or is_sales_or_finance(user)

def can_delete_project_sow(user) -> bool:
    return is_admin(user) or is_sales_or_finance(user)

def can_view_project_sow_versions(user) -> bool:
    """Version history — Admin and Sales/Finance."""
    return is_admin(user) or is_sales_or_finance(user)


# ── Ownership check ───────────────────────────────────────────────────────────

def owns_document(user, doc: Document) -> bool:
    """
    For educational certificates:
    Non-admin users can only manage their own documents.
    Admin can manage anyone's documents.
    """
    if is_admin(user):
        return True
    if doc.category == Document.CATEGORY_EDUCATIONAL:
        return str(doc.user_id) == str(user.id)
    return True
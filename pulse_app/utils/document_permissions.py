# pulse_app/utils/document_permissions.py
"""
Role-based permission checks for document endpoints.

Permission Matrix:
  Role              | Educational Certs        | Project Docs             | Client Docs
  ------------------|--------------------------|--------------------------|---------------------------
  Any User          | upload/edit/delete/update| ✗                        | ✗
  Sales & Finance   | ✗                        | upload/edit/update       | upload/edit/update
  Admin             | view/upload/edit         | view/upload/edit         | view/upload/edit

Notes:
  - "Any User" means ALL authenticated users for their OWN educational certificates only
  - Sales & Finance role names: "Sales", "Finance" (case-insensitive match)
  - Admin role name: "Admin" (case-insensitive match)
  - Admin can view all; other roles can only access their own scope
"""

from pulse_app.model.document import Document

SALES_FINANCE_ROLES = {"sales", "finance"}
ADMIN_ROLES         = {"admin"}


def _role_name(user) -> str:
    """Return lowercase role name or empty string."""
    if user.role and user.role.name:
        return user.role.name.strip().lower()
    return ""


def is_admin(user) -> bool:
    return _role_name(user) in ADMIN_ROLES


def is_sales_or_finance(user) -> bool:
    return _role_name(user) in SALES_FINANCE_ROLES


# ── Upload permission ─────────────────────────────────────────────────────────

def can_upload(user, category: str) -> bool:
    if is_admin(user):
        return True
    if category == Document.CATEGORY_EDUCATIONAL:
        return True                      # any authenticated user
    if category in (Document.CATEGORY_PROJECT, Document.CATEGORY_CLIENT):
        return is_sales_or_finance(user)
    return False


# ── Edit / Update permission ──────────────────────────────────────────────────

def can_edit(user, category: str) -> bool:
    """Edit = replace file or rename. Same rules as upload."""
    return can_upload(user, category)


# ── Delete permission ─────────────────────────────────────────────────────────

def can_delete(user, category: str) -> bool:
    if is_admin(user):
        return True
    if category == Document.CATEGORY_EDUCATIONAL:
        return True                      # any user can delete their own
    # Sales/Finance cannot delete — only upload/edit/update
    return False


# ── View/List permission ──────────────────────────────────────────────────────

def can_view(user, category: str) -> bool:
    if is_admin(user):
        return True
    if category == Document.CATEGORY_EDUCATIONAL:
        return True                      # user can view own certs
    if category in (Document.CATEGORY_PROJECT, Document.CATEGORY_CLIENT):
        return is_sales_or_finance(user)
    return False


# ── Ownership check (educational certs) ──────────────────────────────────────

def owns_document(user, doc: Document) -> bool:
    """
    For educational certificates: a non-admin user can only
    manage their own documents.
    """
    if is_admin(user):
        return True
    if doc.category == Document.CATEGORY_EDUCATIONAL:
        return str(doc.user_id) == str(user.id)
    return True   # project/client docs — ownership is at role level, not user level
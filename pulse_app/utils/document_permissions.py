# pulse_app/utils/document_permissions.py
"""
Document permission helpers.

Permission matrix:
  Role              Upload  Update  Delete  Download  List  Versions
  ──────────────────────────────────────────────────────────────────
  Admin             ✓       ✓       ✓       ✓         ✓     ✓
  Sales             ✓       ✓       ✓       ✓         ✓     ✓
  Finance           ✓       ✓       ✓       ✓         ✓     ✓
  All other roles   ✗       ✗       ✗       ✗         ✓     ✓

Role names are matched case-insensitively against user.role.name.
"""

_WRITE_ROLES = {"admin", "sales", "finance"}


def _role(user) -> str:
    """Return lowercase role name for user, or '' if not set."""
    try:
        return (user.role.name or "").strip().lower()
    except AttributeError:
        return ""


def _is_write_role(user) -> bool:
    return _role(user) in _WRITE_ROLES


# ── Client SOW ────────────────────────────────────────────────────────────────

def can_upload_client_sow(user) -> bool:
    return _is_write_role(user)

def can_view_client_sow(user) -> bool:
    return True  # all authenticated users

def can_update_client_sow(user) -> bool:
    return _is_write_role(user)

def can_delete_client_sow(user) -> bool:
    return _is_write_role(user)

def can_download_client_sow(user) -> bool:
    return _is_write_role(user)

def can_view_client_sow_versions(user) -> bool:
    return True  # all authenticated users


# ── Project SOW ───────────────────────────────────────────────────────────────

def can_upload_project_sow(user) -> bool:
    return _is_write_role(user)

def can_view_project_sow(user) -> bool:
    return True  # all authenticated users

def can_update_project_sow(user) -> bool:
    return _is_write_role(user)

def can_delete_project_sow(user) -> bool:
    return _is_write_role(user)

def can_download_project_sow(user) -> bool:
    return _is_write_role(user)

def can_view_project_sow_versions(user) -> bool:
    return True  # all authenticated users
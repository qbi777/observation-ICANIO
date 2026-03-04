# pulse_app/constants/user_codes.py
"""
User CRUD response codes.
Synchronised with user_messages.json
"""


class UserCodes:

    # ── Success ───────────────────────────────────────────────────────────────
    class Success:
        USER_CREATED_SUCCESSFULLY          = "USER-001"
        USER_FETCHED_SUCCESSFULLY          = "USER-002"
        USER_UPDATED_SUCCESSFULLY          = "USER-003"
        USER_DELETED_SUCCESSFULLY          = "USER-004"
        DROPDOWN_FETCHED_SUCCESSFULLY      = "DROPDOWN-001"

    # ── Invalid Data ──────────────────────────────────────────────────────────
    class InvalidData:
        INVALID_USER_DATA                  = "USER-400"

    # ── Not Found ─────────────────────────────────────────────────────────────
    class NotFound:
        USER_NOT_FOUND                     = "USER-404"

    # ── Server Error ──────────────────────────────────────────────────────────
    class ServerError:
        USER_SERVER_ERROR                  = "USER-500"
# pulse_app/constants/user_codes.py
"""
User response codes.
Synchronised with user_messages.json
"""


class UserCodes:

    class Success:
        USER_CREATED_SUCCESSFULLY          = "USER-001"
        USER_FETCHED_SUCCESSFULLY          = "USER-002"
        USER_UPDATED_SUCCESSFULLY          = "USER-003"
        USER_DELETED_SUCCESSFULLY          = "USER-004"
        USER_LIST_FETCHED_SUCCESSFULLY     = "USER-005"
        USER_SEEDED_SUCCESSFULLY           = "USER-006"
        DROPDOWN_FETCHED_SUCCESSFULLY      = "DROPDOWN-001"

    class NotFound:
        USER_NOT_FOUND                     = "USER-404"

    class Validation:
        INVALID_USER_DATA                  = "USER-400"
        USER_SERVER_ERROR                  = "USER-500"
        CANNOT_DELETE_SELF                 = "USER-401"
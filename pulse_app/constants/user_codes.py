"""
User CRUD Operation Codes
Synchronized with messages JSON
"""

class UserCodes:
    # Success
    CREATED      = "USER-001"
    FETCHED      = "USER-002"
    UPDATED      = "USER-003"
    DELETED      = "USER-004"

    # Error
    INVALID_DATA = "USER-400"
    NOT_FOUND    = "USER-404"
    SERVER_ERROR = "USER-500"
# pulse_app/constants/project/rr_codes.py
"""
Resource Allocation Request response codes.
Synchronised with project_messages.json  (RR-* block).
"""


class RRCodes:

    class Success:
        EMPLOYEES_FETCHED       = "RR-001"
        REQUEST_CREATED         = "RR-002"
        REQUESTS_FETCHED        = "RR-003"
        REQUEST_APPROVED        = "RR-004"
        REQUEST_REJECTED        = "RR-005"
        REQUEST_CANCELLED       = "RR-006"
        DM_TEAM_FETCHED         = "RR-007"

    class NotFound:
        REQUEST_NOT_FOUND       = "RR-NOT-001"
        PROJECT_NOT_FOUND       = "RR-NOT-002"
        EMPLOYEE_NOT_FOUND      = "RR-NOT-003"
        DM_NOT_FOUND            = "RR-NOT-004"

    class Validation:
        INVALID_PAYLOAD         = "RR-VAL-001"
        CANNOT_REQUEST_OWN_TEAM = "RR-VAL-002"
        NOT_THE_RECEIVER        = "RR-VAL-003"
        NOT_PENDING             = "RR-VAL-004"
        REASON_REQUIRED         = "RR-VAL-005"
        DUPLICATE_REQUEST       = "RR-VAL-006"
        CANNOT_CANCEL           = "RR-VAL-007"
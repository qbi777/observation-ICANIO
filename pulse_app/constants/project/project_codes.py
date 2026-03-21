# pulse_app/constants/project/project_codes.py
"""
Project CRUD, Reviewer, Resource Allocation response codes.
Synchronised with project_messages.json
"""


class ProjectCodes:

    class Success:
        PROJECT_CREATED_SUCCESSFULLY           = "PROJECT-001"
        PROJECT_FETCHED_SUCCESSFULLY           = "PROJECT-002"
        PROJECT_UPDATED_SUCCESSFULLY           = "PROJECT-003"
        PROJECT_DELETED_SUCCESSFULLY           = "PROJECT-004"
        REVIEWER_CREATED_SUCCESSFULLY          = "REVIEWER-CREATED"
        REVIEWER_UPDATED_SUCCESSFULLY          = "REVIEWER-UPDATED"
        REVIEWER_FETCHED_SUCCESSFULLY          = "REVIEWER-FETCHED"
        RESOURCE_ALLOCATION_SAVED_SUCCESSFULLY = "RESOURCE-ALLOCATION-SAVED"
        BILLING_TYPE_CREATED_SUCCESSFULLY      = "PROJECT-006"
        BILLING_TYPE_UPDATED_SUCCESSFULLY      = "PROJECT-007"
        BILLING_TYPE_DELETED_SUCCESSFULLY      = "PROJECT-008"
        BILLING_TYPE_FETCHED_SUCCESSFULLY      = "PROJECT-009"

    class NotFound:
        PROJECT_NOT_FOUND                      = "PROJECT-NOT-FOUND"
        REVIEWER_NOT_FOUND                     = "REVIEWER-NOT-FOUND"

    class Validation:
        PROJECT_SERVER_ERROR                   = "PROJECT-005"
        PROJECT_ERROR                          = "PROJECT-ERROR"
        RESOURCE_ALLOCATION_ERROR              = "RESOURCE-ALLOCATION-ERROR"
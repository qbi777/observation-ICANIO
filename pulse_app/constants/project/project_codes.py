# pulse_app/constants/project/project_codes.py
"""
Project CRUD, Reviewer, and Resource Allocation response codes.
Synchronised with project_messages.json
"""

from pulse_app.constants.project.base import BaseProjectCodes


class ProjectCodes(BaseProjectCodes):

    # ── Project CRUD ──────────────────────────────────────────────────────────
    PROJECT_CREATED_SUCCESSFULLY          = "PROJECT-001"
    PROJECT_FETCHED_SUCCESSFULLY          = "PROJECT-002"
    PROJECT_UPDATED_SUCCESSFULLY          = "PROJECT-003"
    PROJECT_DELETED_SUCCESSFULLY          = "PROJECT-004"
    PROJECT_SERVER_ERROR                  = "PROJECT-005"
    PROJECT_NOT_FOUND                     = "PROJECT-NOT-FOUND"
    PROJECT_ERROR                         = "PROJECT-ERROR"

    # ── Reviewer ──────────────────────────────────────────────────────────────
    REVIEWER_CREATED_SUCCESSFULLY         = "REVIEWER-CREATED"
    REVIEWER_UPDATED_SUCCESSFULLY         = "REVIEWER-UPDATED"
    REVIEWER_NOT_FOUND                    = "REVIEWER-NOT-FOUND"

    # ── Resource Allocation ───────────────────────────────────────────────────
    RESOURCE_ALLOCATION_SAVED_SUCCESSFULLY = "RESOURCE-ALLOCATION-SAVED"
    RESOURCE_ALLOCATION_ERROR             = "RESOURCE-ALLOCATION-ERROR"
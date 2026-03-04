# pulse_app/constants/project/devops_codes.py
"""
DevOps Execution response codes — Checklist and Review.
Synchronised with project_messages.json (DEVOPS section)
"""

from pulse_app.constants.project.base import BaseProjectCodes


class DevOpsCodes(BaseProjectCodes):

    # ── DevOps Checklist ──────────────────────────────────────────────────────
    DEVOPS_CHECKLIST_CREATED_SUCCESSFULLY = "DEVOPS-CHECKLIST-001"
    DEVOPS_CHECKLIST_UPDATED_SUCCESSFULLY = "DEVOPS-CHECKLIST-002"
    DEVOPS_CHECKLIST_DELETED_SUCCESSFULLY = "DEVOPS-CHECKLIST-003"
    DEVOPS_CHECKLIST_DUPLICATE            = "DEVOPS-CHECKLIST-DUPLICATE"
    DEVOPS_CHECKLIST_ERROR                = "DEVOPS-CHECKLIST-ERROR"
    DEVOPS_MIGRATE_ERROR                  = "DEVOPS-MIGRATE-ERROR"

    # ── DevOps Review ─────────────────────────────────────────────────────────
    DEVOPS_REVIEW_CREATED_SUCCESSFULLY    = "DEVOPS-REVIEW-001"
    DEVOPS_REVIEW_UPDATED_SUCCESSFULLY    = "DEVOPS-REVIEW-002"
    DEVOPS_REVIEW_DELETED_SUCCESSFULLY    = "DEVOPS-REVIEW-003"
    DEVOPS_REVIEW_ERROR                   = "DEVOPS-REVIEW-ERROR"
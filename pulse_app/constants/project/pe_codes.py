# pulse_app/constants/project/pe_codes.py
"""
Project Execution response codes — Category, Outcome, Sub-Outcome, Review.
Synchronised with project_messages.json (PE section)
"""

from pulse_app.constants.project.base import BaseProjectCodes


class PECodes(BaseProjectCodes):

    # ── PE Category ───────────────────────────────────────────────────────────
    PE_CATEGORY_CREATED_SUCCESSFULLY      = "PE-CATEGORY-001"
    PE_CATEGORY_UPDATED_SUCCESSFULLY      = "PE-CATEGORY-002"
    PE_CATEGORY_DELETED_SUCCESSFULLY      = "PE-CATEGORY-003"
    PE_CATEGORY_DUPLICATE                 = "PE-CATEGORY-DUPLICATE"
    PE_CATEGORY_ERROR                     = "PE-CATEGORY-ERROR"

    # ── PE Outcome ────────────────────────────────────────────────────────────
    PE_OUTCOME_CREATED_SUCCESSFULLY       = "PE-OUTCOME-001"
    PE_OUTCOME_UPDATED_SUCCESSFULLY       = "PE-OUTCOME-002"
    PE_OUTCOME_DELETED_SUCCESSFULLY       = "PE-OUTCOME-003"
    PE_OUTCOME_DUPLICATE                  = "PE-OUTCOME-DUPLICATE"
    PE_OUTCOME_ERROR                      = "PE-OUTCOME-ERROR"

    # ── PE Sub-Outcome ────────────────────────────────────────────────────────
    PE_SUB_OUTCOME_CREATED_SUCCESSFULLY   = "PE-SUB-OUTCOME-001"
    PE_SUB_OUTCOME_UPDATED_SUCCESSFULLY   = "PE-SUB-OUTCOME-002"
    PE_SUB_OUTCOME_DELETED_SUCCESSFULLY   = "PE-SUB-OUTCOME-003"
    PE_SUB_OUTCOME_DUPLICATE              = "PE-SUB-OUTCOME-DUPLICATE"
    PE_SUB_OUTCOME_ERROR                  = "PE-SUB-OUTCOME-ERROR"

    # ── PE Review ─────────────────────────────────────────────────────────────
    PE_REVIEW_CREATED_SUCCESSFULLY        = "PE-REVIEW-001"
    PE_REVIEW_UPDATED_SUCCESSFULLY        = "PE-REVIEW-002"
    PE_REVIEW_ERROR                       = "PE-REVIEW-ERROR"
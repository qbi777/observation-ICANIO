# pulse_app/constants/project/tech_codes.py
"""
Tech Execution response codes — Category, Metric, Weightage, Review.
Synchronised with project_messages.json (TECH section)
"""

from pulse_app.constants.project.base import BaseProjectCodes


class TechCodes(BaseProjectCodes):

    # ── Tech Category ─────────────────────────────────────────────────────────
    TECH_CATEGORY_CREATED_SUCCESSFULLY    = "TECH-CATEGORY-001"
    TECH_CATEGORY_UPDATED_SUCCESSFULLY    = "TECH-CATEGORY-002"
    TECH_CATEGORY_DELETED_SUCCESSFULLY    = "TECH-CATEGORY-003"
    TECH_CATEGORY_DUPLICATE               = "TECH-CATEGORY-DUPLICATE"
    TECH_CATEGORY_ERROR                   = "TECH-CATEGORY-ERROR"

    # ── Tech Metric ───────────────────────────────────────────────────────────
    TECH_METRIC_CREATED_SUCCESSFULLY      = "TECH-METRIC-001"
    TECH_METRIC_UPDATED_SUCCESSFULLY      = "TECH-METRIC-002"
    TECH_METRIC_DELETED_SUCCESSFULLY      = "TECH-METRIC-003"
    TECH_METRIC_DUPLICATE                 = "TECH-METRIC-DUPLICATE"
    TECH_METRIC_VALIDATION_ERROR          = "TECH-METRIC-VALIDATION"
    TECH_METRIC_ERROR                     = "TECH-METRIC-ERROR"

    # ── Tech Weightage ────────────────────────────────────────────────────────
    TECH_WEIGHTAGE_FETCHED_SUCCESSFULLY   = "TECH-WEIGHTAGE-LIST"
    TECH_WEIGHTAGE_CREATED_SUCCESSFULLY   = "TECH-WEIGHTAGE-001"
    TECH_WEIGHTAGE_UPDATED_SUCCESSFULLY   = "TECH-WEIGHTAGE-002"
    TECH_WEIGHTAGE_DELETED_SUCCESSFULLY   = "TECH-WEIGHTAGE-003"
    TECH_WEIGHTAGE_DUPLICATE              = "TECH-WEIGHTAGE-DUPLICATE"
    TECH_WEIGHTAGE_ERROR                  = "TECH-WEIGHTAGE-ERROR"

    # ── Tech Review ───────────────────────────────────────────────────────────
    TECH_REVIEW_CREATED_SUCCESSFULLY      = "TECH-REVIEW-001"
    TECH_REVIEW_UPDATED_SUCCESSFULLY      = "TECH-REVIEW-002"
    TECH_REVIEW_DELETED_SUCCESSFULLY      = "TECH-REVIEW-003"
    TECH_REVIEW_ERROR                     = "TECH-REVIEW-ERROR"
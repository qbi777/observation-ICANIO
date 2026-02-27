# pulse_app/utils/review_cycle_validator.py
"""
Shared validation utility used by all three GET execution controllers.

Validates:
1. Requested month+year is not before the project's start_date
2. Requested month+year is not in the future beyond current month

Returns either None (valid) or a Response object (invalid — return immediately).
"""

from datetime import datetime
from rest_framework.response import Response

MONTH_ORDER = {
    "January": 1, "February": 2, "March": 3,    "April": 4,
    "May": 5,     "June": 6,     "July": 7,      "August": 8,
    "September": 9, "October": 10, "November": 11, "December": 12
}


def validate_review_period(project, month, year):
    """
    Validates that month+year is a valid review period for the project.

    Returns:
        None        → valid, proceed normally
        Response    → invalid, return this response immediately to the client
    """
    now          = datetime.now()
    current_year = now.year
    current_month_num = now.month

    requested_month_num = MONTH_ORDER.get(month)
    if not requested_month_num:
        return Response({
            "success": False,
            "message": f"Invalid month '{month}'.",
            "data":    {}
        }, status=400)

    # ── Guard 1: Cannot request future months ────────────────────────────────
    if year > current_year or (year == current_year and requested_month_num > current_month_num):
        return Response({
            "success": False,
            "message": f"Reviews for {month} {year} are not available yet. Current period is {now.strftime('%B')} {current_year}.",
            "data":    {}
        }, status=400)

    # ── Guard 2: Cannot request before project start_date ────────────────────
    project_start = project.start_date  # DateField — e.g. 2026-01-15
    project_start_year  = project_start.year
    project_start_month = project_start.month

    if year < project_start_year or (
        year == project_start_year and requested_month_num < project_start_month
    ):
        return Response({
            "success":  False,
            "message":  (
                f"No review exists for {month} {year}. "
                f"This project started in {project_start.strftime('%B %Y')}."
            ),
            "data":     {}
        }, status=404)

    return None  # ✅ Valid — proceed
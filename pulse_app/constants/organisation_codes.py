# pulse_app/constants/organisation_codes.py
"""
Organisation response codes.
Synchronised with organisation_messages.json
"""


class OrgCodes:

    # ── Success ───────────────────────────────────────────────────────────────
    class Success:
        ORG_FETCHED_SUCCESSFULLY           = "ORG-001"
        ORG_LIST_FETCHED_SUCCESSFULLY      = "ORG-002"
        ORG_UPDATED_SUCCESSFULLY           = "ORG-003"
        ORG_SEEDED_SUCCESSFULLY            = "ORG-004"

    # ── Error ─────────────────────────────────────────────────────────────────
    class Error:
        ORG_NOT_FOUND                      = "ORG-NOT-FOUND"
        ORG_VALIDATION_ERROR               = "ORG-VALIDATION"
        ORG_DUPLICATE                      = "ORG-DUPLICATE"
        ORG_EMAIL_INVALID                  = "ORG-EMAIL-INVALID"
        ORG_UPDATE_FAILED                  = "ORG-UPDATE-FAILED"
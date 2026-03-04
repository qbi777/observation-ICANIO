# pulse_app/constants/client_codes.py
"""
Client response codes.
Synchronised with client_messages.json
"""


class ClientCodes:

    # ── Success ───────────────────────────────────────────────────────────────
    class Success:
        CLIENT_CREATED_SUCCESSFULLY              = "CLIENT-001"
        CLIENT_LIST_FETCHED_SUCCESSFULLY         = "CLIENT-002"
        CLIENT_DETAIL_FETCHED_SUCCESSFULLY       = "CLIENT-003"
        CLIENT_UPDATED_SUCCESSFULLY              = "CLIENT-004"
        CLIENT_DELETED_SUCCESSFULLY              = "CLIENT-005"
        DELIVERY_MANAGER_FETCHED_SUCCESSFULLY    = "CLIENT-DM-001"

    # ── Not Found ─────────────────────────────────────────────────────────────
    class NotFound:
        CLIENT_NOT_FOUND                         = "CLIENT-404"

    # ── Foreign Key ───────────────────────────────────────────────────────────
    class ForeignKey:
        REGION_NOT_FOUND                         = "CLIENT-REGION-404"
        USER_NOT_FOUND                           = "CLIENT-USER-404"
        ORGANISATION_NOT_FOUND                   = "CLIENT-ORG-404"
# pulse_app/constants/validation_codes.py
"""
Validation error codes.
Synchronised with validation_messages.json
"""


class ValidationCodes:

    # ── Input ─────────────────────────────────────────────────────────────────
    class Input:
        FIELD_REQUIRED                     = "VAL-001"
        FIELD_CANNOT_BE_BLANK              = "VAL-002"
        FIELD_CANNOT_BE_NULL               = "VAL-003"
        INVALID_INPUT_DATA                 = "VAL-015"
        NAME_ALREADY_EXISTS                = "VAL-016"
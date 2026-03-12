# pulse_app/constants/organisation_codes.py

"""
Organisation response codes.
Synchronised with organisation_messages.json

Add ORG-005 and ORG-006 to organisation_messages.json:

  "ORG-005": {
    "httpStatus": 201,
    "type": "SUCCESS",
    "message": "Organisation created successfully",
    "description": "New organisation record created via API"
  },
  "ORG-006": {
    "httpStatus": 200,
    "type": "SUCCESS",
    "message": "Organisation deleted successfully",
    "description": "Organisation soft-deleted (is_deleted=True, is_active=False)"
  }
"""


class OrgCodes:

    class Success:
        ORG_FETCHED_SUCCESSFULLY      = "ORG-001"
        ORG_LIST_FETCHED_SUCCESSFULLY = "ORG-002"
        ORG_UPDATED_SUCCESSFULLY      = "ORG-003"
        ORG_SEEDED_SUCCESSFULLY       = "ORG-004"
        ORG_CREATED_SUCCESSFULLY      = "ORG-005"
        ORG_DELETED_SUCCESSFULLY      = "ORG-006"

    class NotFound:
        ORG_NOT_FOUND                 = "ORG-NOT-FOUND"

    class Validation:
        ORG_VALIDATION_ERROR          = "ORG-VALIDATION"
        ORG_DUPLICATE                 = "ORG-DUPLICATE"
        ORG_EMAIL_INVALID             = "ORG-EMAIL-INVALID"
        ORG_UPDATE_FAILED             = "ORG-UPDATE-FAILED"
"""
pulse_app/constants/document_codes.py
"""


class DocumentCodes:

    class Success:
        DOCUMENT_UPLOADED_SUCCESSFULLY = "DOC-001"
        DOCUMENT_LISTED_SUCCESSFULLY   = "DOC-002"
        DOCUMENT_VERSION_LISTED        = "DOC-003"
        DOCUMENT_UPDATED_SUCCESSFULLY  = "DOC-004"
        DOCUMENT_DOWNLOADED            = "DOC-005"
        DOCUMENT_DELETED_SUCCESSFULLY  = "DOC-006"

    class NotFound:
        DOCUMENT_NOT_FOUND = "DOC-101"

    class Validation:
        INVALID_CATEGORY   = "DOC-201"
        NO_FILE_PROVIDED   = "DOC-202"
        FILE_TOO_LARGE     = "DOC-203"
        UNSUPPORTED_TYPE   = "DOC-204"
        PERMISSION_DENIED  = "DOC-205"

    class Error:
        S3_UPLOAD_FAILED         = "DOC-301"
        S3_DELETE_FAILED         = "DOC-302"
        S3_URL_GENERATION_FAILED = "DOC-303"
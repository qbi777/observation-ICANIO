# pulse_app/constants/document_codes.py

class DocumentCodes:

    class Success:
        DOCUMENT_UPLOADED_SUCCESSFULLY = "DOC-001"
        DOCUMENT_LISTED_SUCCESSFULLY   = "DOC-002"
        DOCUMENT_UPDATED_SUCCESSFULLY  = "DOC-003"
        DOCUMENT_DELETED_SUCCESSFULLY  = "DOC-004"
        DOCUMENT_VERSION_LISTED        = "DOC-005"
        DOCUMENT_DOWNLOADED            = "DOC-006"

    class NotFound:
        DOCUMENT_NOT_FOUND = "DOC-NOT-FOUND"

    class Error:
        S3_UPLOAD_FAILED         = "DOC-S3-UPLOAD-FAILED"
        S3_DELETE_FAILED         = "DOC-S3-DELETE-FAILED"
        S3_URL_GENERATION_FAILED = "DOC-S3-URL-FAILED"

    class Validation:
        NO_FILE_PROVIDED  = "DOC-VAL-001"
        INVALID_CATEGORY  = "DOC-VAL-002"
        PERMISSION_DENIED = "DOC-VAL-003"   # Only Admin / Sales / Finance
        FILE_TOO_LARGE    = "DOC-VAL-004"
        SOW_REQUIRED      = "DOC-VAL-005"
        INVALID_JSON      = "DOC-VAL-006"
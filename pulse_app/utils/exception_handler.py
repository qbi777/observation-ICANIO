import logging

from django.conf import settings
from rest_framework.views import exception_handler
from rest_framework.response import Response
from rest_framework import status
from rest_framework_simplejwt.exceptions import (
    InvalidToken,
    TokenError,
    AuthenticationFailed,
)
from rest_framework.exceptions import (
    AuthenticationFailed as DRFAuthenticationFailed,
    NotAuthenticated,
)

logger = logging.getLogger(__name__)

class AppException(Exception):
    """Custom exception for application-specific errors with error codes"""

    def __init__(self, code,data=None):
        self.code = code
        self.data = data
        super().__init__(code)


def get_error(code):
    """Retrieve error details from settings by error code."""
    return getattr(settings, "ERROR_MESSAGES", {}).get(code)


def get_success_message(code):
    """Retrieve success message details from settings by message code."""
    return getattr(settings, "SUCCESS_MESSAGES", {}).get(code)


def api_response(code, data=None, errors=None):
    """
    Single common response builder: looks up code in SUCCESS_MESSAGES or ERROR_MESSAGES.
    Use this for consistent response format and so logging can be added in one place.
    """
    msg = get_success_message(code) or get_error(code)
    if msg:
        is_success = msg.get("type") == "SUCCESS"
        payload = {
            "success": is_success,
            "code": code,
            "message": msg.get("message", "OK" if is_success else "Error"),
            "data": data if data is not None else {},
        }
        if not is_success and errors is not None:
            payload["errors"] = str(errors) if not isinstance(errors, dict) else errors
        status_code = msg.get("httpStatus", status.HTTP_200_OK if is_success else status.HTTP_500_INTERNAL_SERVER_ERROR)
        return Response(payload, status=status_code)
    # Unknown code: treat as error
    logger.warning("Unknown response code: %s", code)
    return Response(
        {"success": False, "code": code, "message": "Something went wrong", "data": data or {}},
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


def success_response(code, data=None):
    """
    Create a standardized success response. Use api_response() for codes that may be in project_messages.
    """
    msg = get_success_message(code)
    if not msg:
        logger.warning("Success code not in SUCCESS_MESSAGES: %s", code)
        return Response(
            {"success": True, "message": "Success", "data": data or {}},
            status=status.HTTP_200_OK,
        )
    return Response(
        {"success": True, "message": msg["message"], "data": data if data is not None else {}},
        status=msg.get("httpStatus", status.HTTP_200_OK),
    )


def format_validation_errors(serializer_errors):
    """
    Convert serializer validation errors into a human-readable message
    Returns only the first error for cleaner UI display
    Resolves VAL-xxx error codes to their messages from seeting

    Args:
        serializer_errors: Dictionary of field errors from serializer (single object)
                          or List of error dictionaries (bulk with many=True)

    Returns:
        Formatted error message string (first error only)
    """
    all_errors = settings.ERROR_MESSAGES

    def resolve_error_message(error_value):
        """Helper to resolve error code to message"""
        error_str = str(error_value)
        # Check if it's an error code (e.g., VAL-001)
        if error_str.startswith("VAL-") and error_str in all_errors:
            return all_errors[error_str].get("message", error_str)
        return error_str

    # Handle bulk validation errors (list of error dicts)
    if isinstance(serializer_errors, list):
        # Get the first item with errors
        for idx, item_errors in enumerate(serializer_errors):
            if item_errors:  # If this item has errors
                # Format as "fieldName error message" (no "Item X:" prefix, keep camelCase)
                for field, errors in item_errors.items():
                    # Keep field name as-is (camelCase)
                    field_name = field
                    if isinstance(errors, list) and len(errors) > 0:
                        error_msg = resolve_error_message(errors[0])
                        return f"{field_name} {error_msg.lower()}"
                    else:
                        error_msg = resolve_error_message(errors)
                        return f"{field_name} {error_msg.lower()}"
        return "Validation error in bulk data"

    # Handle single object validation errors (dict)
    for field, errors in serializer_errors.items():
        # Keep field name as-is (camelCase format)
        field_name = field

        # Handle list of errors for the field
        if isinstance(errors, list) and len(errors) > 0:
            # Resolve error code to message if it's a VAL-xxx code
            error_msg = resolve_error_message(errors[0])
            return f"{field_name} {error_msg.lower()}"
        else:
            # Resolve single error
            error_msg = resolve_error_message(errors)
            return f"{field_name} {error_msg.lower()}"

    # Fallback if no errors found
    return "Validation error"


def validation_error_response(serializer_errors):
    """
    Create a standardized validation error response with code, type, and message
    Automatically extracts error code from serializer errors

    Args:
        serializer_errors: Serializer validation errors dict or list

    Returns:
        Response object with formatted error message
    """
    all_errors = settings.ERROR_MESSAGES

    def extract_error_code(errors):
        """Extract the first VAL-xxx error code from serializer errors"""
        # Handle bulk validation errors (list of error dicts)
        if isinstance(errors, list):
            for item_errors in errors:
                if item_errors:
                    for field, field_errors in item_errors.items():
                        if isinstance(field_errors, list) and len(field_errors) > 0:
                            error_str = str(field_errors[0])
                            if error_str.startswith("VAL-") and error_str in all_errors:
                                return error_str
                        else:
                            error_str = str(field_errors)
                            if error_str.startswith("VAL-") and error_str in all_errors:
                                return error_str

        # Handle single object validation errors (dict)
        elif isinstance(errors, dict):
            for field, field_errors in errors.items():
                if isinstance(field_errors, list) and len(field_errors) > 0:
                    error_str = str(field_errors[0])
                    if error_str.startswith("VAL-") and error_str in all_errors:
                        return error_str
                else:
                    error_str = str(field_errors)
                    if error_str.startswith("VAL-") and error_str in all_errors:
                        return error_str

        # Default to generic validation error
        return "VAL-001"  # FIELD_REQUIRED or INVALID_INPUT_DATA

    # Extract error code from serializer errors
    code = extract_error_code(serializer_errors)
    err = get_error(code)

    # Format the validation errors into a readable message
    formatted_message = format_validation_errors(serializer_errors)

    return Response(
        {
            "success": False,
            "message": formatted_message,
            "data": {},
        },
        status=err["httpStatus"] if err else 400,
    )


def custom_exception_handler(exc, context):
    """
    Global exception handler: use AppException for domain errors; all responses and logging in one place.
    """
    # Handle custom AppException (single place to add logging for app exceptions)
    if isinstance(exc, AppException):
        logger.info("AppException: code=%s, data=%s", exc.code, getattr(exc, "data", None))
        err = get_error(exc.code)
        if err:
            return Response(
                {
                    "success": False,
                    "code": exc.code,
                    "message": err.get("message", "Error"),
                    "data": exc.data if exc.data is not None else {},
                },
                status=err.get("httpStatus", status.HTTP_400_BAD_REQUEST),
            )
        logger.warning("AppException code not in ERROR_MESSAGES: %s", exc.code)
        return Response(
            {"success": False, "code": exc.code, "message": "Unknown Error", "data": {}},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    try:
        # Map JWT exceptions to error codes
        if isinstance(exc, NotAuthenticated):
            err = get_error("AUTH-016")  # Authentication required
            if err:
                return Response(
                    {
                        "success": False,
                        "message": err["message"],
                        "data": {},
                    },
                    status=err["httpStatus"],
                )

        if isinstance(exc, (InvalidToken, TokenError)):
            # Check if it's an expired token
            if "expired" in str(exc).lower():
                error_code = "AUTH-018"  # Token expired
            else:
                error_code = "AUTH-017"  # Invalid token

            err = get_error(error_code)
            if err:
                return Response(
                    {
                        "success": False,
                        "message": err["message"],
                        "data": {},
                    },
                    status=err["httpStatus"],
                )

        if isinstance(exc, (AuthenticationFailed, DRFAuthenticationFailed)):
            err = get_error("AUTH-017")  # Invalid token
            if err:
                return Response(
                    {
                        "success": False,
                        "message": err["message"],
                        "data": {},
                    },
                    status=err["httpStatus"],
                )
    except ImportError:
        # If JWT dependencies are not available, return general error
        err = get_error("AUTH-024")
        if err:
            return Response(
                {
                    "success": False,
                    "message": err["message"],
                    "data": {},
                },
                status=err["httpStatus"],
            )

    # Unhandled: delegate to DRF and optionally log (single place for exception logging)
    response = exception_handler(exc, context)
    if response is None:
        logger.exception("Unhandled exception in API view: %s", exc)
    return response


def get_message(code):
    return get_error(code) or {"message": "Something went wrong", "httpStatus": 500}


def error_response(code, error=None):
    """Common error response; use api_response() for codes from project_messages."""
    msg = get_message(code)
    payload = {
        "success": False,
        "code": code,
        "message": msg.get("message", "Error"),
        "data": {},
    }
    if error is not None:
        payload["errors"] = str(error) if not isinstance(error, dict) else error
    return Response(payload, status=msg.get("httpStatus", 500))
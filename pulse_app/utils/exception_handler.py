from rest_framework.views import exception_handler
from rest_framework.response import Response
from django.conf import settings
from rest_framework_simplejwt.exceptions import (
    InvalidToken,
    TokenError,
    AuthenticationFailed,
)
from rest_framework.exceptions import (
    AuthenticationFailed as DRFAuthenticationFailed,
    NotAuthenticated,
)
import json
import os
from django.conf import settings
from rest_framework.response import Response
from rest_framework import status

class AppException(Exception):
    """Custom exception for application-specific errors with error codes"""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def get_error(code):
    """Retrieve error details from settings by error code"""
    errors = settings.ERROR_MESSAGES.get(code)
    return errors


def get_success_message(code):
    """Retrieve success message details from settings by message code"""
    messages = settings.SUCCESS_MESSAGES.get(code)
    return messages


def success_response(code, data=None):
    """
    Create a standardized success response with code, type, and message

    Args:
        code: Success message code (e.g., "USER-011")
        data: Optional data to include in response

    Returns:
        Response object with standardized success format
    """
    msg = get_success_message(code)

    response_data = {
        "success": True,
        "message": msg["message"],
        "data": data if data is not None else {},
    }
    return Response(response_data, status=msg["httpStatus"])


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
    """Custom exception handler for Django REST Framework with consistent format"""

    # Handle custom AppException
    if isinstance(exc, AppException):
        err = get_error(exc.code)
        if err:
            return Response(
                {
                    "success": False,
                    "message": err["message"],
                    "data": {},
                },
                status=err["httpStatus"],
            )
        return Response(
            {
                "success": False,
                "message": "Unknown Error",
                "data": {},
            },
            status=500,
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

    # Default DRF exception handler for other exceptions
    return exception_handler(exc, context)

MESSAGE_FILE_PATH = os.path.join(
    settings.BASE_DIR,
    "pulse_app",
    "message",
    "user_messages.json"
)

with open(MESSAGE_FILE_PATH, "r") as file:
    MESSAGES = json.load(file)


#  Common message loader
def load_message(key):
    return MESSAGES.get(key, {
        "httpStatus": 500,
        "type": "ERROR",
        "message": "Something went wrong",
        "description": "Unexpected error occurred"
    })


# GLOBAL EXCEPTION HANDLER
def custom_api_exception_handler(exc, context):

    # Default fallback (you can customize based on API if needed)
    msg = load_message("DEGREE-002")   # default error

    return Response(
        {
            "success": False,
            "message": msg["message"]
        },
        status=msg["httpStatus"]
    )
MESSAGE_FILE = os.path.join(
    settings.BASE_DIR,
    "pulse_app",
    "message",
    "user_messages.json"
)

with open(MESSAGE_FILE) as f:
    MESSAGES = json.load(f)


def get_message(code):
    return MESSAGES.get(code, {
        "message": "Something went wrong"
    })


def success_response(code, data=None):
    msg = get_message(code)

    return Response(
        {
            "success": True,
            #"code": code,
            "message": msg.get("message", "Success"),
            #"description": msg.get("description", ""),
            "data": data
        },
        status=msg.get("httpStatus", 200)
    )


def error_response(code, error=None):
    msg = get_message(code)

    return Response(
        {
            "success": False,
            "code": code,
            "message": msg.get("message", "Error"),
            "description": msg.get("description", ""),
            "errors": str(error)
        },
        status=msg.get("httpStatus", 500)
    )
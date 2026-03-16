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


# ── Custom Exception ───────────────────────────────────────────────────────────

class AppException(Exception):
    """
    Raise this from any service layer to signal a domain error.
    Always pass a constants code — never a raw string.

    Usage:
        raise AppException(ClientCodes.NotFound.CLIENT_NOT_FOUND)
        raise AppException(AuthCodes.Validation.ACCOUNT_ALREADY_ACTIVATED, data={"is_expired": False})
    """

    def __init__(self, code, data=None):
        self.code = code
        self.data = data
        super().__init__(code)


# ── Message Lookup ─────────────────────────────────────────────────────────────

def _get_message(code):
    """
    Look up a code in SUCCESS_MESSAGES first, then ERROR_MESSAGES.
    Returns the message dict or None if not found.
    """
    messages = getattr(settings, "SUCCESS_MESSAGES", {})
    if code in messages:
        return messages[code]
    return getattr(settings, "ERROR_MESSAGES", {}).get(code)


# ── Single Response Function ───────────────────────────────────────────────────

def success_response(code, data=None, errors=None):
    """
    THE single response function for the entire project.

    Handles both success and error codes — looks up code in SUCCESS_MESSAGES
    then ERROR_MESSAGES. Determines success/failure from the message type field.

    Usage (success):
        return success_response(ClientCodes.Success.CLIENT_CREATED_SUCCESSFULLY, data=client)

    Usage (error — rare, usually errors go via AppException):
        return success_response(ClientCodes.NotFound.CLIENT_NOT_FOUND)

    Args:
        code   — A constants code. Never a raw string.
        data   — The response payload dict. Defaults to {}.
        errors — Optional error detail dict (included only on failure responses).

    Returns:
        DRF Response with shape:
        {
            "success": true | false,
            "code":    "CLIENT-001",
            "message": "Client created successfully",
            "data":    {}
        }
    """
    msg = _get_message(code)

    if msg:
        is_success = msg.get("type") == "SUCCESS"
        payload = {
            "success":  is_success,
            "code":     code,
            "message":  msg.get("message", "OK" if is_success else "Error"),
            "data":     data if data is not None else {},
        }
        if not is_success and errors is not None:
            payload["errors"] = errors if isinstance(errors, dict) else str(errors)

        http_status = msg.get(
            "httpStatus",
            status.HTTP_200_OK if is_success else status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
        return Response(payload, status=http_status)

    # Code not found in any message file — log and return 500
    logger.warning("success_response: unknown code '%s'", code)
    return Response(
        {
            "success": False,
            "code":    code,
            "message": "Something went wrong",
            "data":    data or {},
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


# ── Validation Error Response ──────────────────────────────────────────────────

def _resolve_message(error_value):
    """Resolve a VAL-xxx code to its human-readable message, or return as-is."""
    error_str = str(error_value)
    all_errors = getattr(settings, "ERROR_MESSAGES", {})
    if error_str.startswith("VAL-") and error_str in all_errors:
        return all_errors[error_str].get("message", error_str)
    return error_str


def _format_validation_errors(serializer_errors):
    """
    Extract the first field error from serializer errors and return a
    human-readable string. Resolves VAL-xxx codes to messages.
    Handles both single object errors (dict) and bulk errors (list of dicts).
    """
    def first_error(errors_dict):
        for field, errors in errors_dict.items():
            if isinstance(errors, dict):
                return first_error(errors)
            if isinstance(errors, list) and errors and isinstance(errors[0], dict):
                return first_error(errors[0])
            first = errors[0] if isinstance(errors, list) else errors
            msg = _resolve_message(first)
            return msg if msg else "Validation error"
        return "Validation error"

    if isinstance(serializer_errors, list):
        for item in serializer_errors:
            if item:
                return first_error(item)
        return "Validation error in bulk data"

    return first_error(serializer_errors)


def _extract_val_code(serializer_errors):
    """
    Extract the first VAL-xxx code from serializer errors.
    Falls back to VAL-001 if none found.
    """
    all_errors = getattr(settings, "ERROR_MESSAGES", {})

    def scan(errors_dict):
        for field, field_errors in errors_dict.items():
            first = (field_errors[0] if isinstance(field_errors, list) else field_errors)
            error_str = str(first)
            if error_str.startswith("VAL-") and error_str in all_errors:
                return error_str
        return None

    if isinstance(serializer_errors, list):
        for item in serializer_errors:
            if item:
                result = scan(item)
                if result:
                    return result
    elif isinstance(serializer_errors, dict):
        result = scan(serializer_errors)
        if result:
            return result

    return "VAL-001"


def validation_error_response(serializer_errors):
    """
    Build a standardized response for DRF serializer validation failures.

    Called when serializer.is_valid() returns False and you need to
    return the error to the client.

    Usage in controller:
        serializer = MySerializer(data=request.data)
        if not serializer.is_valid():
            return validation_error_response(serializer.errors)

    Note: With raise_exception=True you don't need this — DRF calls
    custom_exception_handler automatically. Use this only when you are
    manually checking is_valid().
    """
    code            = _extract_val_code(serializer_errors)
    err             = _get_message(code)
    formatted_msg   = _format_validation_errors(serializer_errors)
    http_status     = err["httpStatus"] if err else status.HTTP_400_BAD_REQUEST

    return Response(
        {
            "success": False,
            "code":    code,
            "message": formatted_msg,
            "data":    {},
        },
        status=http_status,
    )


# ── Global Exception Handler ───────────────────────────────────────────────────

def custom_exception_handler(exc, context):
    """
    Registered in settings.py as REST_FRAMEWORK["EXCEPTION_HANDLER"].
    Catches all unhandled exceptions from API views.

    Flow:
        AppException    → domain error  → looks up code in ERROR_MESSAGES
        JWT errors      → auth errors   → maps to AUTH-xxx codes
        Other DRF exc   → delegates to DRF default handler
        Unknown exc     → logs + returns None (DRF returns 500)
    """

    # ── AppException — domain errors from services ─────────────────────────
    if isinstance(exc, AppException):
        logger.info("AppException: code=%s data=%s", exc.code, exc.data)
        err = _get_message(exc.code)
        if err:
            return Response(
                {
                    "success": False,
                    "code":    exc.code,
                    "message": err.get("message", "Error"),
                    "data":    exc.data if exc.data is not None else {},
                },
                status=err.get("httpStatus", status.HTTP_400_BAD_REQUEST),
            )
        logger.warning("AppException code not in messages: %s", exc.code)
        return Response(
            {"success": False, "code": exc.code, "message": "Unknown Error", "data": {}},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    # ── JWT / Auth exceptions ───────────────────────────────────────────────
    if isinstance(exc, NotAuthenticated):
        err = _get_message("AUTH-016")
        if err:
            return Response(
                {"success": False, "code": "AUTH-016", "message": err["message"], "data": {}},
                status=err["httpStatus"],
            )

    if isinstance(exc, (InvalidToken, TokenError)):
        error_code = "AUTH-018" if "expired" in str(exc).lower() else "AUTH-017"
        err = _get_message(error_code)
        if err:
            return Response(
                {"success": False, "code": error_code, "message": err["message"], "data": {}},
                status=err["httpStatus"],
            )

    if isinstance(exc, (AuthenticationFailed, DRFAuthenticationFailed)):
        err = _get_message("AUTH-017")
        if err:
            return Response(
                {"success": False, "code": "AUTH-017", "message": err["message"], "data": {}},
                status=err["httpStatus"],
            )

    # ── Unhandled — delegate to DRF ────────────────────────────────────────
    response = exception_handler(exc, context)
    if response is None:
        logger.exception("Unhandled exception in API view: %s", exc)
    return response
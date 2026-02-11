import json
import os
import logging

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from rest_framework.views import exception_handler
from rest_framework.response import Response
from rest_framework import status
from rest_framework.exceptions import ValidationError, NotFound, PermissionDenied

logger = logging.getLogger(__name__)

# 🔹 Load Client Messages
MESSAGES_PATH = os.path.join(
    settings.BASE_DIR,
    'pulse_app',
    'messages',
    'client_messages.json'
)

try:
    with open(MESSAGES_PATH, 'r') as file:
        CLIENT_MESSAGES = json.load(file)
except Exception as e:
    logger.error("Unable to load client_messages.json", exc_info=True)
    CLIENT_MESSAGES = {}


def get_message(code):
    """
    Fetch message config by code
    """
    return CLIENT_MESSAGES.get(code, {
        "httpStatus": 500,
        "type": "ERROR",
        "message": "Internal Server Error",
        "description": "Unexpected error occurred"
    })

from rest_framework.response import Response
from rest_framework import status

def build_response(code, data=None, errors=None):
    msg = get_message(code)

    return Response(
        {
            "success": msg["type"] == "SUCCESS",
            "code": code,
            "message": msg["message"],
            "description": msg.get("description"),
            "data": data,
            "errors": errors
        },
        status=msg.get("httpStatus", status.HTTP_500_INTERNAL_SERVER_ERROR)
    )


def custom_api_exception_handler(exc, context):
    """
    Centralized API Exception Handler
    """
    # DRF default handling
    response = exception_handler(exc, context)

    # 🔴 Validation Error
    if isinstance(exc, ValidationError):
        return build_response(
            "CLIENT-004",
            errors=response.data if response else str(exc)
        )

    # 🔴 Not Found
    if isinstance(exc, (NotFound, ObjectDoesNotExist)):
        return build_response(
            "CLIENT-005",
            errors=response.data if response else "Resource not found"
        )

    # 🔴 Permission Error
    if isinstance(exc, PermissionDenied):
        return build_response(
            "CLIENT-003",
            errors="Permission denied"
        )

    # 🔴 Unhandled Exception
    logger.error("Unhandled exception", exc_info=True)
    return build_response(
        "CLIENT-500",
        errors=str(exc)
    )
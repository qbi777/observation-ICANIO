from rest_framework.response import Response
from rest_framework.exceptions import APIException
from rest_framework import status
from django.conf import settings


class AppException(APIException):
    """
    Custom exception using error codes from auth_messages.json
    """

    def __init__(self, error_code, custom_message=None):
        self.error_code = error_code
        error_data = settings.ERROR_MESSAGES.get(error_code, {})

        self.status_code = error_data.get('httpStatus', status.HTTP_400_BAD_REQUEST)
        self.default_detail = custom_message or error_data.get('message', 'An error occurred')
        self.default_code = error_code

        super().__init__(detail=self.default_detail, code=self.default_code)


def success_response(code, data=None):
    """
    Returns success response using message code
    """
    msg_data = settings.SUCCESS_MESSAGES.get(code, {})

    return Response({
        "success": True,
        "message": msg_data.get("message", "Success"),
        "data": data
    }, status=msg_data.get("httpStatus", status.HTTP_200_OK))


def validation_error_response(errors):
    """
    Convert serializer errors to custom format
    Required by AuthService
    """
    formatted_errors = {}

    for field, error_list in errors.items():
        if isinstance(error_list, list) and len(error_list) > 0:
            formatted_errors[field] = str(error_list[0])
        else:
            formatted_errors[field] = str(error_list)

    return Response({
        "success": False,
        "message": "Validation failed",
        "errors": formatted_errors
    }, status=status.HTTP_400_BAD_REQUEST)


def custom_exception_handler(exc, context):
    """
    Global exception handler for DRF
    """
    from rest_framework.views import exception_handler as drf_exception_handler

    response = drf_exception_handler(exc, context)

    if isinstance(exc, AppException):
        return Response({
            "success": False,
            "message": str(exc.detail),
            "error_code": exc.error_code,
            "errors": None
        }, status=exc.status_code)

    if response is not None:
        return Response({
            "success": False,
            "message": "An error occurred",
            "errors": response.data
        }, status=response.status_code)

    return Response({
        "success": False,
        "message": "Internal server error",
        "errors": str(exc)
    }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
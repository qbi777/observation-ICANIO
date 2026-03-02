"""
Auth controller: login and SSO.
"""
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny

from pulse_app.serializers.sso_serializers import GoogleSSOSerializer
from pulse_app.service.auth_service import AuthService
from pulse_app.service.sso_service import SSOService
from pulse_app.utils.exception_handler import validation_error_response


@api_view(['POST'])
@permission_classes([AllowAny])
def login(request):
    """
    Login user and generate JWT tokens
    """
    return AuthService.login(request)


@api_view(["POST"])
@permission_classes([AllowAny])
def google_sso_login(request):
    """
    POST /auth/sso/google
    Body: { "authCode": "<google_authorization_code>", "redirectUri": "<redirect_uri>" }
    """
    serializer = GoogleSSOSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)

    return SSOService.google_login(
        request,
        serializer.validated_data["authCode"],
        serializer.validated_data["redirectUri"],
    )

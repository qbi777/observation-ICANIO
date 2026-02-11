from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from ..services.auth_service import AuthService


@api_view(['POST'])
@permission_classes([AllowAny])
def login(request):
    """
    Login user and generate JWT tokens
    """
    return AuthService.login(request)
# pulse_app/utils/jwt_utils.py
from rest_framework_simplejwt.tokens import RefreshToken


class JWTTokenUtils:
    """
    Utility class for JWT token generation
    """

    @staticmethod
    def generate_tokens_for_user(user):
        """
        Generate access and refresh tokens for a user

        Args:
            user: User model instance

        Returns:
            dict: Dictionary containing access and refresh tokens
        """
        refresh = RefreshToken.for_user(user)

        return {
            'access': str(refresh.access_token),
            'refresh': str(refresh)
        }
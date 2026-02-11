"""
Utility module for verification and validation functions
"""
import os
from rest_framework.response import Response
from rest_framework import status


def verify_secret_key(request):
    """
    Verify the internal secret key from request header
    
    Args:
        request: Django request object
        
    Returns:
        tuple: (is_valid, error_response)
               is_valid: Boolean indicating if secret key is valid
               error_response: Response object if invalid, None if valid
    """
    SEED_SECRET_KEY = os.getenv("SEED_SECRET_KEY")
    
    if not SEED_SECRET_KEY:
        return False, Response(
            {
                "success": False,
                "message": "Server configuration error: SEED_SECRET_KEY not set",
                "error": "Internal server error"
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
    
    # Get secret key from request headers
    # Support both 'X-Seed-Key' and 'Authorization' headers
    secret_key = request.headers.get('X-Seed-Key') or \
                 request.headers.get('Authorization', '').replace('Bearer ', '')
    
    if not secret_key:
        return False, Response(
            {
                "success": False,
                "message": "Unauthorized: Missing secret key",
                "error": "X-Seed-Key header or Authorization Bearer token is required"
            },
            status=status.HTTP_401_UNAUTHORIZED
        )
    
    # Verify the secret key
    if secret_key != SEED_SECRET_KEY:
        return False, Response(
            {
                "success": False,
                "message": "Unauthorized: Invalid secret key",
                "error": "The provided secret key is invalid"
            },
            status=status.HTTP_403_FORBIDDEN
        )
    
    return True, None

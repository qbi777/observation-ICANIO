# pulse_app/middleware/otp_auth_key_middleware.py
"""
OTPAuthKeyMiddleware
════════════════════
Protects the forgot-password flow endpoints only:

    POST  /api/v1/auth/forgot-password   (send OTP + resend OTP)
    POST  /api/v1/auth/verify-otp
    POST  /api/v1/auth/reset-password

Both UI and API must send this header on these 3 endpoints:
    X-OTP-Auth-Key: <value of OTP_AUTH_KEY in .env>

All other endpoints are completely unaffected.

.env  (server)
──────────────
OTP_AUTH_KEY=your-strong-secret-key-here

.env  (UI)
──────────
OTP_AUTH_KEY=your-strong-secret-key-here   ← same value

Generate key once:
    python -c "import secrets; print(secrets.token_hex(32))"
"""

import logging
import os
from django.http import JsonResponse

logger = logging.getLogger(__name__)

PROTECTED_PATHS = {
    "/api/v1/auth/forgot-password",
    "/api/v1/auth/verify-otp",
    "/api/v1/auth/reset-password",
}


class OTPAuthKeyMiddleware:

    def __init__(self, get_response):
        self.get_response = get_response
        self._auth_key = os.getenv("OTP_AUTH_KEY", "").strip()
        if not self._auth_key:
            raise RuntimeError(
                "OTP_AUTH_KEY is not set in .env. "
                "Generate: python -c \"import secrets; print(secrets.token_hex(32))\""
            )

    def __call__(self, request):
        path = request.path.rstrip("/")

        # Only check OTP-flow endpoints
        if path not in PROTECTED_PATHS:
            return self.get_response(request)

        incoming_key = request.headers.get("X-OTP-Auth-Key", "").strip()

        if not incoming_key:
            logger.warning("OTPAuthKeyMiddleware: missing key | path=%s | ip=%s",
                           path, request.META.get("REMOTE_ADDR"))
            return JsonResponse({
                "success": False,
                "code":    "AUTH-KEY-001",
                "message": "Missing OTP auth key. Include X-OTP-Auth-Key header.",
                "data":    {},
            }, status=401)

        if incoming_key != self._auth_key:
            logger.warning("OTPAuthKeyMiddleware: invalid key | path=%s | ip=%s",
                           path, request.META.get("REMOTE_ADDR"))
            return JsonResponse({
                "success": False,
                "code":    "AUTH-KEY-002",
                "message": "Invalid OTP auth key.",
                "data":    {},
            }, status=401)

        return self.get_response(request)
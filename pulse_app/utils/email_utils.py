# pulse_app/utils/email_utils.py
"""
Utility functions for sending emails.
"""
import logging
import random
import string

from django.conf import settings
from django.core.mail import send_mail
from django.core.cache import cache
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


def send_otp_email(user, otp):
    """Send OTP password reset email."""
    html_content = render_to_string(
        "otp_mail.html",
        {
            "name":  user.first_name,
            "email": user.email,
            "otp":   otp,
        },
    )
    send_mail(
        subject="Your Password Reset OTP",
        message=f"Your OTP is {otp}. Valid for 10 minutes.",
        from_email=settings.EMAIL_HOST_USER,
        recipient_list=[user.email],
        html_message=html_content,
    )
    logger.info("OTP email sent to %s", user.email)

def send_password_reset_success_email(user):
    """Send confirmation email after successful password reset."""
    from datetime import datetime

    html_content = render_to_string(
        "password_reset_success_mail.html",
        {
            "name":       user.first_name,
            "email":      user.email,
            "reset_time": datetime.utcnow().strftime("%B %d, %Y at %I:%M %p UTC"),
            "login_url":  f"{settings.FRONTEND_URL}/login",
        },
    )
    send_mail(
        subject="Your Password Has Been Reset Successfully",
        message="Your password has been reset successfully.",
        from_email=settings.EMAIL_HOST_USER,
        recipient_list=[user.email],
        html_message=html_content,
    )
    logger.info("Password reset confirmation email sent to %s", user.email)

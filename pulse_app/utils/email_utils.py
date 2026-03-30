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


def send_invitation_email(user, organization_name):
    """
    Sends activation email to invited user.
    Generates a UID + token and renders activation_mail.html.
    Called synchronously from send_invitation_email_async Celery task.
    """
    uid   = urlsafe_base64_encode(force_bytes(user.id))
    token = PasswordResetTokenGenerator().make_token(user)
    activation_link = f"{settings.FRONTEND_URL}/activate/{uid}/{token}"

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
    logger.info("Activation email sent to %s", user.email)


def send_resource_request_email(request_obj, notification_type, context):
    """
    Sends a resource request lifecycle email directly via SMTP.
    Called as Celery fallback when Redis is unavailable.

    notification_type: request_sent | approved | rejected | allocated | dm1_allocated
    context: fully-resolved dict from _build_email_context()
    """
    TEMPLATE_MAP = {
        "request_sent":  "resource_request_sent.html",
        "approved":      "resource_request_approved.html",
        "rejected":      "resource_request_rejected.html",
        "allocated":     "resource_request_allocated.html",
        "dm1_allocated": "resource_request_allocated.html",
    }
    SUBJECT_MAP = {
        "request_sent":  "Resource Request from {requesting_dm_name}",
        "approved":      "Your Resource Request Has Been Approved — {project_name}",
        "rejected":      "Your Resource Request Has Been Rejected",
        "allocated":     "You Have Been Allocated to {project_name}",
        "dm1_allocated": "You Have Been Allocated to {project_name}",
    }

    template = TEMPLATE_MAP.get(notification_type)
    if not template:
        logger.error("send_resource_request_email unknown type=%s", notification_type)
        return

    try:
        subject      = SUBJECT_MAP[notification_type].format(**context)
        html_content = render_to_string(template, context)
        send_mail(
            subject=subject,
            message="Please view this email in an HTML-compatible client.",
            from_email=settings.EMAIL_HOST_USER,
            recipient_list=[context.get("_recipient_email", "")],
            html_message=html_content,
        )
        logger.info(
            "send_resource_request_email sent type=%s to=%s",
            notification_type, context.get("_recipient_email"),
        )
    except Exception as exc:
        logger.exception(
            "send_resource_request_email failed type=%s: %s",
            notification_type, exc,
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

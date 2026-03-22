# pulse_app/utils/email_utils.py
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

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

    html_content = render_to_string(
        "activation_mail.html",
        {
            "name":              user.first_name,
            "email":             user.email,
            "organization_name": organization_name,
            "activation_link":   activation_link,
        },
    )

    send_mail(
        subject="You're Invited",
        message="Activate your account",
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
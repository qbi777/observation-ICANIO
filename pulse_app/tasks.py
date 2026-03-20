"""
pulse_app/tasks.py

Celery async tasks for all email notifications in Pulse.

Tasks:
  send_invitation_email_async          — existing user invite (moved to async)
  send_resource_request_email_task     — cross-DM request lifecycle emails
  send_direct_allocation_email_task    — DM-01 allocates own employee

All tasks:
  - Retry up to 3 times with 60-second back-off on failure
  - Write a ResourceAllocationRequestEmailLog row after every attempt
  - Never raise after max retries — log and exit gracefully
"""
import logging
from celery import shared_task
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)

# ── Template map ──────────────────────────────────────────────────────────────
TEMPLATE_MAP = {
    "request_sent": "resource_request_sent.html",
    "approved":     "resource_request_approved.html",
    "rejected":     "resource_request_rejected.html",
    "allocated":    "resource_request_allocated.html",
    "dm1_allocated": "resource_request_allocated.html",  # same template, different context flag
}

SUBJECT_MAP = {
    "request_sent": "Resource Request from {requesting_dm_name}",
    "approved":     "Your Resource Request Has Been Approved — {project_name}",
    "rejected":     "Your Resource Request Has Been Rejected",
    "allocated":    "You Have Been Allocated to {project_name}",
    "dm1_allocated":"You Have Been Allocated to {project_name}",
}


# ── Resource request lifecycle emails ────────────────────────────────────────

@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_resource_request_email_task(
    self,
    notification_type: str,
    request_id: str,
    recipient_id: str,
    context_override: dict,
):
    """
    Sends a resource request lifecycle email and writes an audit log row.

    context_override is the fully-resolved context dict built by the service
    layer at dispatch time — the task does NOT re-query the DB for context
    (the request record may change between dispatch and execution).

    A log row is ALWAYS written — is_sent=True on success, False on failure.
    """
    from pulse_app.model.resource_allocation_request import ResourceAllocationRequest
    from pulse_app.model.resource_allocation_request_email_log import ResourceAllocationRequestEmailLog
    from pulse_app.model.user import User

    recipient = None
    is_sent   = False
    try:
        recipient = User.objects.filter(id=recipient_id).first()
        if not recipient:
            logger.error(
                "send_resource_request_email_task recipient not found id=%s", recipient_id
            )
            return

        template = TEMPLATE_MAP.get(notification_type)
        if not template:
            logger.error(
                "send_resource_request_email_task unknown type=%s", notification_type
            )
            return

        subject_tpl = SUBJECT_MAP.get(notification_type, "Notification from Pulse")
        subject = subject_tpl.format(**context_override)

        html_content = render_to_string(template, context_override)

        send_mail(
            subject=subject,
            message="Please view this email in an HTML-compatible client.",
            from_email=settings.EMAIL_HOST_USER,
            recipient_list=[recipient.email],
            html_message=html_content,
        )
        is_sent = True
        logger.info(
            "send_resource_request_email_task sent type=%s request=%s to=%s",
            notification_type, request_id, recipient.email,
        )

    except Exception as exc:
        logger.exception(
            "send_resource_request_email_task failed type=%s request=%s: %s",
            notification_type, request_id, exc,
        )
        try:
            raise self.retry(exc=exc)
        except self.MaxRetriesExceededError:
            logger.error(
                "send_resource_request_email_task max retries exceeded "
                "type=%s request=%s", notification_type, request_id,
            )

    finally:
        # Always write the audit log row
        try:
            req_obj = ResourceAllocationRequest.objects.filter(id=request_id).first()
            if req_obj:
                ResourceAllocationRequestEmailLog.objects.create(
                    request=req_obj,
                    notification_type=notification_type,
                    sent_to=recipient,
                    sent_at=timezone.now(),
                    is_sent=is_sent,
                )
        except Exception as log_exc:
            logger.exception(
                "send_resource_request_email_task failed to write log: %s", log_exc
            )


# ── DM-01 direct allocation email ────────────────────────────────────────────

@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_direct_allocation_email_task(self, recipient_id: str, context: dict):
    """
    Sends an allocation notification email when DM-01 directly assigns
    one of their own employees to a project (no cross-DM request).
    Uses the same resource_request_allocated.html template with
    allocated_by_own_dm=True so the template shows the correct copy.
    No request record → no email log row (no request FK to reference).
    """
    from pulse_app.model.user import User

    try:
        recipient = User.objects.filter(id=recipient_id).first()
        if not recipient:
            logger.error(
                "send_direct_allocation_email_task recipient not found id=%s", recipient_id
            )
            return

        subject_tpl = SUBJECT_MAP["dm1_allocated"]
        subject     = subject_tpl.format(**context)
        html        = render_to_string("resource_request_allocated.html", context)

        send_mail(
            subject=subject,
            message="Please view this email in an HTML-compatible client.",
            from_email=settings.EMAIL_HOST_USER,
            recipient_list=[recipient.email],
            html_message=html,
        )
        logger.info(
            "send_direct_allocation_email_task sent to=%s", recipient.email
        )

    except Exception as exc:
        logger.exception(
            "send_direct_allocation_email_task failed recipient=%s: %s",
            recipient_id, exc,
        )
        try:
            raise self.retry(exc=exc)
        except self.MaxRetriesExceededError:
            logger.error(
                "send_direct_allocation_email_task max retries exceeded recipient=%s",
                recipient_id,
            )


# ── User invitation (moved to async) ─────────────────────────────────────────

@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_invitation_email_async(self, user_id: str, org_name: str):
    """
    Async replacement for the synchronous send_invitation_email() call
    in user_service.invite_user(). Same logic, non-blocking.
    """
    from pulse_app.model.user import User
    from pulse_app.utils.email_utils import send_invitation_email

    try:
        user = User.objects.get(id=user_id)
        send_invitation_email(user, org_name)
        logger.info("send_invitation_email_async sent to=%s", user.email)

    except Exception as exc:
        logger.exception(
            "send_invitation_email_async failed user=%s: %s", user_id, exc
        )
        try:
            raise self.retry(exc=exc)
        except self.MaxRetriesExceededError:
            logger.error(
                "send_invitation_email_async max retries exceeded user=%s", user_id
            )
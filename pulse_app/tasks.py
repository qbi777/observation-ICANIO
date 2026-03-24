"""
pulse_app/tasks.py

Thread-based async email — no Celery, no Redis required.
All email tasks run in background threads spawned by Django.
The API response is returned immediately; email sends in the background.

Drop-in replacement for the Celery version:
  - Same function names
  - Same call signature (.delay() still works — see AsyncTask wrapper below)
  - No changes needed in service layer

Single terminal workflow:
    python manage.py runserver
    that is it. No redis-server. No celery worker.
"""
import logging
import threading
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)


# ── Template and subject maps ─────────────────────────────────────────────────

TEMPLATE_MAP = {
    "request_sent":  "resource_request_sent.html",
    "approved":      "resource_request_approved.html",
    "rejected":      "resource_request_rejected.html",
    "allocated":     "resource_request_allocated.html",
    "dm1_allocated": "resource_request_allocated.html",
}

SUBJECT_MAP = {
    "request_sent":  "Resource Request from {requesting_dm_name}",
    "approved":      "Your Resource Request Has Been Approved - {project_name}",
    "rejected":      "Your Resource Request Has Been Rejected",
    "allocated":     "You Have Been Allocated to {project_name}",
    "dm1_allocated": "You Have Been Allocated to {project_name}",
}


# ── AsyncTask wrapper ─────────────────────────────────────────────────────────

class AsyncTask:
    """
    Wraps any function so it can be called via .delay(**kwargs).
    Calling .delay() spawns a daemon thread and returns immediately.

    This makes the service layer code identical whether you use
    Celery or this thread-based approach — no service changes needed.

        my_task.delay(arg1="x", arg2="y")   # non-blocking, spawns thread
        my_task(arg1="x", arg2="y")          # blocking, runs directly (tests)
    """

    def __init__(self, fn):
        self.fn = fn
        self.__name__ = fn.__name__
        self.__doc__  = fn.__doc__

    def __call__(self, *args, **kwargs):
        """Direct call — runs synchronously. Useful for unit tests."""
        return self.fn(*args, **kwargs)

    def delay(self, *args, **kwargs):
        """
        Non-blocking — runs fn in a background daemon thread.
        Returns immediately. Never blocks the API response.
        """
        thread = threading.Thread(
            target=self._run_safe,
            args=args,
            kwargs=kwargs,
            daemon=True,
        )
        thread.start()
        logger.info("AsyncTask.delay started thread for %s", self.fn.__name__)

    def _run_safe(self, *args, **kwargs):
        """Runs the task and catches all exceptions — thread never crashes silently."""
        try:
            self.fn(*args, **kwargs)
        except Exception as exc:
            logger.exception(
                "AsyncTask thread failed in %s: %s", self.fn.__name__, exc,
            )


def async_task(fn):
    """Decorator — wraps a function as an AsyncTask."""
    return AsyncTask(fn)


# ── Write email audit log ─────────────────────────────────────────────────────

def _write_email_log(request_id, notification_type, recipient, is_sent):
    """Writes one row to resource_allocation_request_email_logs after every attempt."""
    try:
        from pulse_app.model.resource_allocation_request import ResourceAllocationRequest
        from pulse_app.model.resource_allocation_request_email_log import (
            ResourceAllocationRequestEmailLog,
        )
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
        logger.exception("_write_email_log failed: %s", log_exc)


# ── Core SMTP send ────────────────────────────────────────────────────────────

def _send_email_now(recipient_email, subject, template_name, context):
    """Sends one email via Django SMTP. Returns True on success, False on failure."""
    try:
        html = render_to_string(template_name, context)
        send_mail(
            subject=subject,
            message="Please view this email in an HTML-compatible client.",
            from_email=settings.EMAIL_HOST_USER,
            recipient_list=[recipient_email],
            html_message=html,
            fail_silently=False,
        )
        logger.info("Email sent  template=%s  to=%s", template_name, recipient_email)
        return True
    except Exception as exc:
        logger.exception(
            "Email SMTP failed  template=%s  to=%s  error=%s",
            template_name, recipient_email, exc,
        )
        return False


# ── Task 1: Resource request lifecycle emails ─────────────────────────────────

@async_task
def send_resource_request_email_task(
    notification_type: str,
    request_id: str,
    recipient_id: str,
    context_override: dict,
):
    """
    Sends one lifecycle email for a resource request.
    Runs in a background thread — API response is not held up.
    Writes one email log row after every attempt (success or failure).

    notification_type: request_sent | approved | rejected | allocated | dm1_allocated
    """
    from pulse_app.model.user import User

    recipient = None
    is_sent   = False

    try:
        recipient = User.objects.filter(id=recipient_id).first()
        if not recipient:
            logger.error(
                "send_resource_request_email_task: recipient not found id=%s",
                recipient_id,
            )
            return

        template = TEMPLATE_MAP.get(notification_type)
        if not template:
            logger.error(
                "send_resource_request_email_task: unknown notification_type=%s",
                notification_type,
            )
            return

        subject_tpl = SUBJECT_MAP.get(notification_type, "Notification from Pulse")
        subject     = subject_tpl.format(**context_override)

        is_sent = _send_email_now(
            recipient.email, subject, template, context_override
        )

    except Exception as exc:
        logger.exception(
            "send_resource_request_email_task failed type=%s request=%s: %s",
            notification_type, request_id, exc,
        )

    finally:
        _write_email_log(request_id, notification_type, recipient, is_sent)


# ── Task 2: DM direct allocation email ───────────────────────────────────────

@async_task
def send_direct_allocation_email_task(recipient_id: str, context: dict):
    """
    Sends an allocation email when DM-01 directly assigns their own employee.
    Uses resource_request_allocated.html with allocated_by_own_dm=True.
    No email log row — no request FK to reference for direct allocations.
    """
    from pulse_app.model.user import User

    try:
        recipient = User.objects.filter(id=recipient_id).first()
        if not recipient:
            logger.error(
                "send_direct_allocation_email_task: recipient not found id=%s",
                recipient_id,
            )
            return

        subject = SUBJECT_MAP["dm1_allocated"].format(**context)
        _send_email_now(
            recipient.email,
            subject,
            "resource_request_allocated.html",
            context,
        )

    except Exception as exc:
        logger.exception(
            "send_direct_allocation_email_task failed recipient=%s: %s",
            recipient_id, exc,
        )


# ── Task 3: User invitation email ─────────────────────────────────────────────

@async_task
def send_invitation_email_async(user_id: str, org_name: str):
    """
    Sends a user invitation/activation email in a background thread.
    Drop-in async replacement for the synchronous send_invitation_email()
    in user_service.invite_user().
    """
    from pulse_app.model.user import User
    from pulse_app.utils.email_utils import send_invitation_email

    try:
        user = User.objects.get(id=user_id)
        send_invitation_email(user, org_name)
        logger.info("send_invitation_email_async sent to=%s", user.email)
    except Exception as exc:
        logger.exception(
            "send_invitation_email_async failed user=%s: %s", user_id, exc,
        )
# pulse_app/utils/audit_logger.py
import logging
from pulse_app.model.audit_log import AuditLog   # ✅ fixed import

logger = logging.getLogger(__name__)


def log_audit(
    module:  str,
    step:    str,
    status:  str,
    user=    None,
    request= None,
):
    ip_address = None
    user_agent = None

    if request:
        x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
        if x_forwarded_for:
            ip_address = x_forwarded_for.split(",")[0].strip()
        else:
            ip_address = request.META.get("REMOTE_ADDR")
        user_agent = request.META.get("HTTP_USER_AGENT", "")

    # Save to DB
    try:
        AuditLog.objects.create(
            module=     module,
            user=       user,
            step=       step,
            status=     status,
            ip_address= ip_address,
            user_agent= user_agent,
        )
    except Exception as e:
        logger.error("Failed to save audit log to DB: %s", str(e))

    # Log to terminal
    log_msg = (
        f"AUDIT | "
        f"module={module} | "
        f"step={step} | "
        f"status={status} | "
        f"user_id={user.id if user else 'N/A'} | "
        f"ip={ip_address}"
    )

    if status == AuditLog.Status.SUCCESS:
        logger.info(log_msg)
    else:
        logger.warning(log_msg)
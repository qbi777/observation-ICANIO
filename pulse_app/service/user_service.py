"""
pulse_app/service/user_service.py

Auth-related user flows.

Forgot-password flow
─────────────────────
Step 1  forgot_password(email)
        → check email exists in DB
        → if not found → raise USER_NOT_FOUND
        → generate 6-digit OTP
        → save to otp_verifications table (expires 5 min, resend after 1 min)
        → send OTP email

Step 1b resend_otp(email)
        → check 1-min cooldown
        → delete old OTP, generate new one
        → new 5-min window starts from NOW

Step 2  verify_otp(email, otp)
        → check OTP matches and not expired
        → delete OTP from DB immediately on success

Step 3  reset_password(email, new_password)
        → validate password strength
        → set new password
        → send confirmation email

No tokens. No session keys. Just the OTP in DB.
Security is handled by OTPAuthKeyMiddleware (X-OTP-Auth-Key header).
"""

import jwt
import logging
import random
import string
import re

from datetime import datetime, timedelta
from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.utils import timezone

from pulse_app.model.otp import OTPVerification
from pulse_app.model.user import User
from pulse_app.utils.exception_handler import AppException, success_response
from pulse_app.utils.audit_logger import log_audit
from pulse_app.model.audit_log import AuditLog
from pulse_app.utils.email_utils import send_otp_email, send_password_reset_success_email
from pulse_app.constants.auth_codes import AuthCodes

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Invite / Activation (unchanged)
# ─────────────────────────────────────────────────────────────────────────────

def invite_user(user, org_name):
    if user.password and user.password.strip() != "":
        return success_response(AuthCodes.Validation.PASSWORD_ALREADY_SET)
    _send_invitation_email(user, org_name)
    return success_response(AuthCodes.Success.INVITATION_SENT_SUCCESSFULLY)


def _send_invitation_email(user, organization_name):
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


# ─────────────────────────────────────────────────────────────────────────────
# Verify Activation / Set Password (unchanged)
# ─────────────────────────────────────────────────────────────────────────────

def verify_activation(uid, token):
    try:
        decoded_uid = force_str(urlsafe_base64_decode(uid))
        user        = User.objects.get(id=decoded_uid)
    except Exception:
        raise AppException(AuthCodes.NotFound.USER_NOT_FOUND)

    if user.password and user.password.strip() != "":
        raise AppException(AuthCodes.Validation.ACCOUNT_ALREADY_ACTIVATED, data={
            "is_activated": True, "is_expired": False,
        })

    if not PasswordResetTokenGenerator().check_token(user, token):
        raise AppException(AuthCodes.Validation.INVALID_ACTIVATION_LINK, data={
            "is_activated": False, "is_expired": True,
        })

    payload = {
        "user_id": str(user.id),
        "exp":     datetime.utcnow() + timedelta(
                       minutes=settings.ACTIVATION_TOKEN_EXPIRE_MINUTES),
        "type":    "activation",
    }
    access_token = jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")
    return {"uid": uid, "name": user.first_name, "access_token": access_token}


def set_password(uid, password, access_token):
    try:
        decoded_uid = force_str(urlsafe_base64_decode(uid))
        user        = User.objects.get(id=decoded_uid)
    except Exception:
        raise AppException(AuthCodes.Validation.INVALID_ACTIVATION_LINK)

    try:
        payload = jwt.decode(access_token, settings.SECRET_KEY, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise AppException(AuthCodes.Warning.TOKEN_EXPIRED_WARNING)
    except jwt.InvalidTokenError:
        raise AppException(AuthCodes.Validation.INVALID_TOKEN)

    if payload.get("user_id") != str(user.id):
        raise AppException(AuthCodes.Validation.INVALID_TOKEN)

    if len(password) < 6:
        raise AppException(AuthCodes.Validation.PASSWORD_TOO_SHORT)

    user.set_password(password)
    user.is_active     = True
    user.is_firstlogin = False
    user.save()


# ─────────────────────────────────────────────────────────────────────────────
# Step 1 — Send OTP
# ─────────────────────────────────────────────────────────────────────────────

def forgot_password(email: str, request=None):
    """
    Check email in DB → generate OTP → save → send email.
    OTP expires in 5 minutes.
    Resend enabled after 1 minute.
    """
    # Check email exists
    try:
        user = User.objects.get(email=email, is_deleted=False)
    except User.DoesNotExist:
        log_audit(
            module=AuditLog.Module.AUTH,
            step=AuditLog.Step.REQUEST_OTP,
            status=AuditLog.Status.FAILED,
            request=request,
        )
        raise AppException(AuthCodes.NotFound.USER_NOT_FOUND)

    now = timezone.now()

    # Delete any existing OTP for this user
    OTPVerification.objects.filter(
        user=user,
        purpose=OTPVerification.Purpose.FORGOT_PASSWORD,
    ).delete()

    # Generate new OTP
    otp = ''.join(random.choices(string.digits, k=6))

    OTPVerification.objects.create(
        user=user,
        purpose=OTPVerification.Purpose.FORGOT_PASSWORD,
        otp=otp,
        expires_at=now + timedelta(minutes=5),
        resend_enabled_at=now + timedelta(minutes=1),
    )

    send_otp_email(user, otp)

    log_audit(
        module=AuditLog.Module.AUTH,
        step=AuditLog.Step.REQUEST_OTP,
        status=AuditLog.Status.SUCCESS,
        user=user,
        request=request,
    )

    logger.info("OTP sent | email=%s | expires in 5 min", email)

    return {
        "otp_expires_in":    300,  # 5 minutes
        "resend_enabled_in": 60,   # 1 minute
    }


# ─────────────────────────────────────────────────────────────────────────────
# Step 1b — Resend OTP
# ─────────────────────────────────────────────────────────────────────────────

def resend_otp(email: str, request=None):
    """
    Check 1-min cooldown → delete old OTP → generate new OTP.
    New 5-min window starts from NOW (resend time).
    """
    try:
        user = User.objects.get(email=email, is_deleted=False)
    except User.DoesNotExist:
        raise AppException(AuthCodes.NotFound.USER_NOT_FOUND)

    # Check 1-min cooldown
    existing = OTPVerification.objects.filter(
        user=user,
        purpose=OTPVerification.Purpose.FORGOT_PASSWORD,
    ).order_by("-created_at").first()

    if existing and not existing.is_resend_allowed():
        raise AppException(
            AuthCodes.Validation.OTP_RESEND_TOO_SOON,
            data={"wait_seconds": existing.resend_wait_seconds()},
        )

    now = timezone.now()

    # Delete old OTP
    OTPVerification.objects.filter(
        user=user,
        purpose=OTPVerification.Purpose.FORGOT_PASSWORD,
    ).delete()

    # Generate new OTP — 5-min window from NOW
    otp = ''.join(random.choices(string.digits, k=6))

    OTPVerification.objects.create(
        user=user,
        purpose=OTPVerification.Purpose.FORGOT_PASSWORD,
        otp=otp,
        expires_at=now + timedelta(minutes=5),
        resend_enabled_at=now + timedelta(minutes=1),
    )

    send_otp_email(user, otp)

    log_audit(
        module=AuditLog.Module.AUTH,
        step=AuditLog.Step.REQUEST_OTP,
        status=AuditLog.Status.SUCCESS,
        user=user,
        request=request,
    )

    logger.info("OTP resent | email=%s | new 5-min window started", email)

    return {
        "otp_expires_in":    300,
        "resend_enabled_in": 60,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Step 2 — Verify OTP
# ─────────────────────────────────────────────────────────────────────────────

def verify_otp(email: str, otp: str, request=None):
    """
    Check OTP matches and not expired.
    Delete OTP from DB immediately on success.
    """
    try:
        user = User.objects.get(email=email, is_deleted=False)
    except User.DoesNotExist:
        raise AppException(AuthCodes.NotFound.USER_NOT_FOUND)

    otp_record = OTPVerification.objects.filter(
        user=user,
        purpose=OTPVerification.Purpose.FORGOT_PASSWORD,
    ).order_by("-created_at").first()

    if not otp_record:
        log_audit(module=AuditLog.Module.AUTH, step=AuditLog.Step.VERIFY_OTP,
                  status=AuditLog.Status.FAILED, request=request)
        raise AppException(AuthCodes.Validation.OTP_EXPIRED)

    if otp_record.is_expired():
        log_audit(module=AuditLog.Module.AUTH, step=AuditLog.Step.VERIFY_OTP,
                  status=AuditLog.Status.FAILED, request=request)
        raise AppException(AuthCodes.Validation.OTP_EXPIRED)

    if otp_record.otp != otp:
        log_audit(module=AuditLog.Module.AUTH, step=AuditLog.Step.VERIFY_OTP,
                  status=AuditLog.Status.FAILED, request=request)
        raise AppException(AuthCodes.Validation.INVALID_OTP)

    # ✅ OTP correct — delete from DB immediately
    otp_record.delete()

    log_audit(module=AuditLog.Module.AUTH, step=AuditLog.Step.VERIFY_OTP,
              status=AuditLog.Status.SUCCESS, user=user, request=request)

    logger.info("OTP verified and deleted | email=%s", email)


# ─────────────────────────────────────────────────────────────────────────────
# Step 3 — Reset Password
# ─────────────────────────────────────────────────────────────────────────────

def reset_password(email: str, new_password: str, request=None):
    """
    Validate password strength → set new password → send confirmation email.
    """
    try:
        user = User.objects.get(email=email, is_deleted=False)
    except User.DoesNotExist:
        raise AppException(AuthCodes.NotFound.USER_NOT_FOUND)

    # Same password check
    if user.check_password(new_password):
        raise AppException(AuthCodes.Warning.SAME_PASSWORD_AS_CURRENT)

    # Password strength validation
    errors = []
    if len(new_password) < 8:
        errors.append("Password must be at least 8 characters.")
    if not re.search(r'[A-Z]', new_password):
        errors.append("Must contain at least one uppercase letter.")
    if not re.search(r'[a-z]', new_password):
        errors.append("Must contain at least one lowercase letter.")
    if not re.search(r'[0-9]', new_password):
        errors.append("Must contain at least one number.")
    if not re.search(r'[!@#$%^&*(),.?\":{}|<>]', new_password):
        errors.append("Must contain at least one special character.")

    if errors:
        log_audit(module=AuditLog.Module.AUTH, step=AuditLog.Step.RESET_PASSWORD,
                  status=AuditLog.Status.FAILED, user=user, request=request)
        raise AppException(AuthCodes.Validation.PASSWORD_TOO_SHORT, data={"errors": errors})

    # Set password
    user.set_password(new_password)
    user.save()

    send_password_reset_success_email(user)

    log_audit(module=AuditLog.Module.AUTH, step=AuditLog.Step.RESET_PASSWORD,
              status=AuditLog.Status.SUCCESS, user=user, request=request)

    logger.info("Password reset | email=%s", email)
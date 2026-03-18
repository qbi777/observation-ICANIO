"""
pulse_app/service/user_service.py

Auth-related user flows: invite, verify activation, set password.
No request/Response objects — pure business logic.
"""
import jwt
import logging
import random
import string
import re

from datetime import datetime, timedelta
from pulse_app.utils.email_utils import send_otp_email, send_password_reset_success_email
from pulse_app.utils.audit_logger import log_audit
from pulse_app.model.audit_log import AuditLog
from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from pulse_app.model.otp import OTPVerification,OTPVerifiedToken
from django.utils import timezone
from pulse_app.model.user import User
from pulse_app.utils.exception_handler import AppException, success_response
from pulse_app.constants.auth_codes import AuthCodes
from pulse_app.service.organisation_service import validate_org

logger = logging.getLogger(__name__)


# ── Invite / Activation Email ─────────────────────────────────

def invite_user(user, org_name):
    """
    Send an activation email to a newly created user.
    Raises AppException if the user already has a password set.
    Returns success_response on send.
    """
    if user.password and user.password.strip() != "":
        return success_response(AuthCodes.Validation.PASSWORD_ALREADY_SET)

    _send_invitation_email(user, org_name)
    return success_response(AuthCodes.Success.INVITATION_SENT_SUCCESSFULLY)


def _send_invitation_email(user, organization_name):
    """Build activation link and send the HTML email."""
    uid   = urlsafe_base64_encode(force_bytes(user.id))
    token = PasswordResetTokenGenerator().make_token(user)

    activation_link = f"{settings.FRONTEND_URL}/activate/{uid}/{token}"
    html_content    = render_to_string(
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


# ── Verify Activation ─────────────────────────────────────────

def verify_activation(uid, token):
    """
    Verify an activation link (uid + token).
    Returns dict with access_token on success.
    Raises AppException on any failure.
    """
    try:
        decoded_uid = force_str(urlsafe_base64_decode(uid))
        user        = User.objects.get(id=decoded_uid)
    except Exception:
        logger.exception("Error decoding UID or fetching user in verify_activation")
        raise AppException(AuthCodes.NotFound.USER_NOT_FOUND)

    # Already activated
    if user.password and user.password.strip() != "":
        raise AppException(AuthCodes.Validation.ACCOUNT_ALREADY_ACTIVATED, data={
            "is_activated": True,
            "is_expired":   False,
        })

    # Invalid or expired token
    if not PasswordResetTokenGenerator().check_token(user, token):
        raise AppException(AuthCodes.Validation.INVALID_ACTIVATION_LINK, data={
            "is_activated": False,
            "is_expired":   True,
        })

    # Issue short-lived JWT for the set-password step
    payload = {
        "user_id": str(user.id),
        "exp":     datetime.utcnow() + timedelta(
                        minutes=settings.ACTIVATION_TOKEN_EXPIRE_MINUTES
                    ),
        "type":    "activation",
    }
    access_token = jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")

    return {
        "uid":          uid,
        "name":         user.first_name,
        "access_token": access_token,
    }


# ── Set Password ──────────────────────────────────────────────

def set_password(uid, password, access_token):
    """
    Set password for a user completing activation.
    Raises AppException on any validation or token failure.
    """
    try:
        decoded_uid = force_str(urlsafe_base64_decode(uid))
        user        = User.objects.get(id=decoded_uid)
    except Exception:
        logger.exception("Error decoding UID or fetching user in set_password")
        raise AppException(AuthCodes.Validation.INVALID_ACTIVATION_LINK)

    try:
        payload = jwt.decode(access_token, settings.SECRET_KEY, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        logger.warning("Activation JWT expired during set_password uid=%s", uid)
        raise AppException(AuthCodes.Warning.TOKEN_EXPIRED_WARNING)
    except jwt.InvalidTokenError:
        logger.warning("Invalid activation JWT during set_password uid=%s", uid)
        raise AppException(AuthCodes.Validation.INVALID_TOKEN)

    if payload.get("user_id") != str(user.id):
        raise AppException(AuthCodes.Validation.INVALID_TOKEN)

    if len(password) < 6:
        raise AppException(AuthCodes.Validation.PASSWORD_TOO_SHORT)

    user.set_password(password)
    user.is_active     = True
    user.is_firstlogin = False
    user.save()


# ── Forgot Password — Step 1: Send OTP ───────────────────────

def forgot_password(email: str, request=None):
    """Delete old OTPs → generate new OTP → save → send email."""
    try:
        user = User.objects.get(email=email, is_deleted=False)
    except User.DoesNotExist:
        log_audit(
            module=  AuditLog.Module.AUTH,
            step=    AuditLog.Step.REQUEST_OTP,
            status=  AuditLog.Status.FAILED,
            request= request,
        )
        raise AppException(AuthCodes.NotFound.USER_NOT_FOUND)

    # Delete all previous OTPs and verified tokens for this user
    OTPVerification.objects.filter(
        user=    user,
        purpose= OTPVerification.Purpose.FORGOT_PASSWORD,
    ).delete()

    OTPVerifiedToken.objects.filter(
        user=    user,
        purpose= OTPVerifiedToken.Purpose.FORGOT_PASSWORD,
    ).delete()

    # Generate new OTP
    otp = ''.join(random.choices(string.digits, k=6))

    # Save to DB with expiry
    OTPVerification.objects.create(
        user=       user,
        purpose=    OTPVerification.Purpose.FORGOT_PASSWORD,
        otp=        otp,
        expires_at= timezone.now() + timedelta(
                        seconds=settings.OTP_EXPIRE_SECONDS
                    ),
    )

    send_otp_email(user, otp)

    log_audit(
        module=  AuditLog.Module.AUTH,
        step=    AuditLog.Step.REQUEST_OTP,
        status=  AuditLog.Status.SUCCESS,
        user=    user,
        request= request,
    )

    logger.info("OTP generated for email=%s", email)
    return None


# ── Forgot Password — Step 2: Verify OTP ─────────────────────

def verify_otp(email: str, otp: str, request=None):
    """
    Verify OTP → delete OTP record → create verified token.
    Verified token proves step 2 was completed.
    """
    try:
        user = User.objects.get(email=email, is_deleted=False)
    except User.DoesNotExist:
        log_audit(
            module=  AuditLog.Module.AUTH,
            step=    AuditLog.Step.VERIFY_OTP,
            status=  AuditLog.Status.FAILED,
            request= request,
        )
        raise AppException(AuthCodes.NotFound.USER_NOT_FOUND)

    # Get latest OTP record for this user
    otp_record = OTPVerification.objects.filter(
        user=    user,
        purpose= OTPVerification.Purpose.FORGOT_PASSWORD,
    ).order_by("-created_at").first()

    # No OTP record found
    if not otp_record:
        log_audit(
            module=  AuditLog.Module.AUTH,
            step=    AuditLog.Step.VERIFY_OTP,
            status=  AuditLog.Status.FAILED,
            request= request,
        )
        raise AppException(AuthCodes.Validation.OTP_EXPIRED)

    # OTP expired
    if otp_record.is_expired():
        log_audit(
            module=  AuditLog.Module.AUTH,
            step=    AuditLog.Step.VERIFY_OTP,
            status=  AuditLog.Status.FAILED,
            request= request,
        )
        raise AppException(AuthCodes.Validation.OTP_EXPIRED)

    # Wrong OTP
    if otp_record.otp != otp:
        log_audit(
            module=  AuditLog.Module.AUTH,
            step=    AuditLog.Step.VERIFY_OTP,
            status=  AuditLog.Status.FAILED,
            request= request,
        )
        raise AppException(AuthCodes.Validation.INVALID_OTP)

    otp_record.delete()


    OTPVerifiedToken.objects.create(
        user=       user,
        purpose=    OTPVerifiedToken.Purpose.FORGOT_PASSWORD,
        expires_at= timezone.now() + timedelta(minutes=5),
    )

    log_audit(
        module=  AuditLog.Module.AUTH,
        step=    AuditLog.Step.VERIFY_OTP,
        status=  AuditLog.Status.SUCCESS,
        user=    user,
        request= request,
    )

    logger.info("OTP verified for email=%s", email)
    return None


# ── Forgot Password — Step 3: Reset Password ─────────────────

def reset_password(email: str, new_password: str, request=None):
    """
    Check verified token exists → validate strength → set new password.
    """
    try:
        user = User.objects.get(email=email, is_deleted=False)
    except User.DoesNotExist:
        log_audit(
            module=  AuditLog.Module.AUTH,
            step=    AuditLog.Step.RESET_PASSWORD,
            status=  AuditLog.Status.FAILED,
            request= request,
        )
        raise AppException(AuthCodes.NotFound.USER_NOT_FOUND)

    # Check verified token exists — proves step 2 was completed
    verified_token = OTPVerifiedToken.objects.filter(
        user=    user,
        purpose= OTPVerifiedToken.Purpose.FORGOT_PASSWORD,
    ).order_by("-created_at").first()

    if not verified_token or verified_token.is_expired():
        log_audit(
            module=  AuditLog.Module.AUTH,
            step=    AuditLog.Step.RESET_PASSWORD,
            status=  AuditLog.Status.FAILED,
            user=    user,
            request= request,
        )
        raise AppException(AuthCodes.Validation.INVALID_OTP)

    # Same password check
    if user.check_password(new_password):
        log_audit(
            module=  AuditLog.Module.AUTH,
            step=    AuditLog.Step.RESET_PASSWORD,
            status=  AuditLog.Status.FAILED,
            user=    user,
            request= request,
        )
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
        log_audit(
            module=  AuditLog.Module.AUTH,
            step=    AuditLog.Step.RESET_PASSWORD,
            status=  AuditLog.Status.FAILED,
            user=    user,
            request= request,
        )
        raise AppException(
            AuthCodes.Validation.PASSWORD_TOO_SHORT,
            data={"errors": errors}
        )

    # Set new password
    user.set_password(new_password)
    user.save()

    # Clean up — delete verified token
    OTPVerifiedToken.objects.filter(
        user=    user,
        purpose= OTPVerifiedToken.Purpose.FORGOT_PASSWORD,
    ).delete()

    send_password_reset_success_email(user)

    log_audit(
        module=  AuditLog.Module.AUTH,
        step=    AuditLog.Step.RESET_PASSWORD,
        status=  AuditLog.Status.SUCCESS,
        user=    user,
        request= request,
    )

    logger.info(
        "PASSWORD_RESET_ATTEMPT | step=reset_password | email=%s | user_id=%s | status=success | timestamp=%s",
        email, user.id, datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    )
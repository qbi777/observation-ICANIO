"""
pulse_app/service/user_service.py

Auth-related user flows: invite, verify activation, set password.
No request/Response objects — pure business logic.
"""
import jwt
import logging
import random
import string

from datetime import datetime, timedelta
from django.core.cache import cache

from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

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
        "exp":     datetime.utcnow() + timedelta(minutes=settings.ACTIVATION_TOKEN_EXPIRE_MINUTES),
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
    user.is_active      = True
    user.is_firstlogin  = False
    user.save()

#send_otp_to_Email

def _send_otp_email(user, otp):       
    """Send OTP via email."""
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

# ── Forgot Password — Step 1: Send OTP ───────────────────────

def forgot_password(email: str):      
    """
    Check email in DB → generate OTP → send email.
    """
    try:
        user = User.objects.get(email=email, is_deleted=False)
    except User.DoesNotExist:
        raise AppException(AuthCodes.NotFound.USER_NOT_FOUND)

    otp = ''.join(random.choices(string.digits, k=6))
    cache_key = f"otp:{email}"
    cache.set(cache_key, otp, timeout=600)

    logger.info("OTP generated for email=%s", email)
    _send_otp_email(user, otp)
    return {"email": email}


def verify_otp(email: str, otp: str):
    """Verify OTP → store verified flag."""
    cache_key = f"otp:{email}"
    cached_otp = cache.get(cache_key)

    if cached_otp is None:
        raise AppException(AuthCodes.Validation.OTP_EXPIRED)

    if cached_otp != otp:
        raise AppException(AuthCodes.Validation.INVALID_OTP)

    cache.delete(cache_key)
    cache.set(f"otp_verified:{email}", True, timeout=600)

    logger.info("OTP verified for email=%s", email)
    return None    


def reset_password(email: str, new_password: str):
    """Check verified flag → set new password."""
    if not cache.get(f"otp_verified:{email}"):
        raise AppException(AuthCodes.Validation.INVALID_OTP)

    try:
        user = User.objects.get(email=email, is_deleted=False)
    except User.DoesNotExist:
        raise AppException(AuthCodes.NotFound.USER_NOT_FOUND)

    if user.check_password(new_password):
        raise AppException(AuthCodes.Warning.SAME_PASSWORD_AS_CURRENT)

    if len(new_password) < 6:
        raise AppException(AuthCodes.Validation.PASSWORD_TOO_SHORT)

    user.set_password(new_password)
    user.save()
    cache.delete(f"otp_verified:{email}")

    logger.info("Password reset successfully for user=%s", user.id)
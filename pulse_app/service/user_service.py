"""
pulse_app/service/user_service.py

Auth-related user flows: invite, verify activation, set password.
No request/Response objects — pure business logic.
"""
import jwt
import logging

from datetime import datetime, timedelta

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
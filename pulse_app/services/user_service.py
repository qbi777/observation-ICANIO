import jwt
from django.conf import settings
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes, force_str
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.template.loader import render_to_string
from django.core.mail import send_mail
from datetime import datetime, timedelta
from pulse_app.model.user import User
from pulse_app.utils.exception_handler import AppException , error_response, success_response
from django.template.loader import render_to_string
from django.core.mail import send_mail
import logging
logger=logging.getLogger(__name__)
########### Send activation email ###############
def invite_user(user, org_name):
    
    if user.password and user.password.strip() != "":
        return error_response("AUTH-041")

    # Otherwise send invitation
    send_invitation_email(user, org_name)

    return success_response("AUTH-043")
def send_invitation_email(user, organization_name):
    
    uid = urlsafe_base64_encode(force_bytes(user.id))
    token = PasswordResetTokenGenerator().make_token(user)

    activation_link = f"{settings.FRONTEND_URL}/activate/{uid}/{token}"

    html_content = render_to_string(
        "activation_mail.html",
        {
            "name": user.first_name,
            "email": user.email,
            "organization_name": organization_name,
            "activation_link": activation_link
        }
    )

    send_mail(
        subject="You're Invited",
        message="Activate your account",
        from_email=settings.EMAIL_HOST_USER,
        recipient_list=[user.email],
        html_message=html_content,
    )
    print("Email sending to:", user.email)


#################### Verify activation ####################
    
def verify_activation(uid, token):
    try:
        decoded_uid = force_str(urlsafe_base64_decode(uid))
        user = User.objects.get(id=decoded_uid)
    except Exception as e:
        logger.exception("Error decoding UID or fetching user")
        raise AppException("AUTH-006")
    if user.password and user.password.strip() != "":
        data = {
            "is_activated": True,
            "is_expired" : False
            }
        raise AppException("AUTH-032", data=data)
    
    token_generator = PasswordResetTokenGenerator()
    if not token_generator.check_token(user, token):
        data = {
            "is_activated": False,  
            "is_expired":True
        }
        raise AppException("AUTH-031", data=data)

    # Generate temporary JWT (10 min)
    payload = {
        "user_id": str(user.id),
        "exp": datetime.utcnow() + timedelta(minutes=settings.ACTIVATION_TOKEN_EXPIRE_MINUTES),
        "type": "activation"
    }

    access_token = jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")

    return {
        "uid": uid,
        "name": user.first_name,
        "access_token": access_token
    }
    
    ############ Set password service #################
    
def set_password(uid, password, access_token):
    try:
        decoded_uid = force_str(urlsafe_base64_decode(uid))
        user = User.objects.get(id=decoded_uid)
    except Exception:
        logger.exception("Error decoding UID or fetching user")
        raise AppException("AUTH-031")

    # Decode JWT
    try:
        payload = jwt.decode(access_token, settings.SECRET_KEY, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        logger.exception("Error decoding UID in set_password")
        raise AppException("AUTH-018")
    except jwt.InvalidTokenError:
        logger.exception("JWT expired during set_password")
        raise AppException("AUTH-017")

    if payload.get("user_id") != str(user.id):
        raise AppException("AUTH-017")
    
    if len(password) < 6:
        raise AppException("AUTH-050")   # Create message: Password too short
    user.set_password(password)
    user.is_active = True
    user.is_firstlogin = False
    user.save() 
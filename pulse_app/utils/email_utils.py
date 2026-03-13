import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

logger = logging.getLogger(__name__)

class ActivationTokenGenerator(PasswordResetTokenGenerator):
    def _make_hash_value(self, user, timestamp):
        return str(user.id) + str(timestamp) + str(user.is_active)

def send_invitation_email(user, organization_name):
    """
    Sends activation email to invited user.
    """

    uid = urlsafe_base64_encode(force_bytes(user.id))
    token = ActivationTokenGenerator().make_token(user)

    activation_link = f"{settings.FRONTEND_URL}/activate/{uid}/{token}"

    html_content = render_to_string(
        "activation_mail.html",
        {
            "name": user.first_name,
            "email": user.email,
            "organization_name": organization_name,
            "activation_link": activation_link,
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
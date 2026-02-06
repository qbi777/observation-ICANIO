from django.db.models.signals import post_migrate
from django.dispatch import receiver
from django.contrib.auth import get_user_model
from dotenv import load_dotenv
import os

load_dotenv()
User = get_user_model()


@receiver(post_migrate)
def create_superadmin(sender, **kwargs):
    """
    Create a superadmin user after migrations are run.
    Only creates if no superuser exists.
    """
    # Check if any superuser already exists
    if not User.objects.filter(is_superuser=True).exists():
        try:
            superadmin = User.objects.create_user(
                email=os.getenv("ADMIN_EMAIL"),
                password=os.getenv("ADMIN_PASSWORD"),
                name='Super Admin',
                is_staff=True,
                is_superuser=True,
                is_active=True,
                first_login=False
            )
            print(f"✓ Superadmin created successfully: {superadmin.email}")
        except Exception as e:
            print(f"✗ Error creating superadmin: {e}")
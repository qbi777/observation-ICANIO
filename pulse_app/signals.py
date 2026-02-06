
from django.db.models.signals import post_migrate
from django.dispatch import receiver
from django.contrib.auth import get_user_model
from django.apps import apps
from dotenv import load_dotenv
import os

load_dotenv()
User = get_user_model()


@receiver(post_migrate)
def create_superadmin(sender, **kwargs):
    """
    Create a default organization and superadmin user after migrations are run.
    Only creates if no superuser exists.
    """

    # Check if any superuser already exists
    if not User.objects.filter(is_superuser=True).exists():
        try:
            # Get Organisation model
            Organisation = apps.get_model('pulse_app', 'Organisation')
            
            # Create default organization
            org, created = Organisation.objects.get_or_create(
                name=os.getenv("DEFAULT_ORG_NAME", "Default Organization"),
                defaults={
                    'contact_email': os.getenv("ADMIN_EMAIL", "admin@example.com"),
                    'region': os.getenv("DEFAULT_ORG_REGION", "Global"),
                    'locality': os.getenv("DEFAULT_ORG_LOCALITY", "Head Office"),
                    'is_active': True,
                }
            )
            
            if created:
                print(f"✓ Organization created: {org.name}")
            else:
                print(f"✓ Organization already exists: {org.name}")
            
            # Create superadmin user with organization
            superadmin = User.objects.create_user(
                email=os.getenv("ADMIN_EMAIL", "admin@example.com"),
                password=os.getenv("ADMIN_PASSWORD", "admin123"),
                name=os.getenv("ADMIN_NAME", "Super Admin"),
                organization=org,  # Link to organization
                is_staff=True,
                is_superuser=False,
                is_active=True,
                first_login=False,
                reporting_allowed=True,
            )
            
            print(f"✓ Superadmin created successfully: {superadmin.email}")
            print(f"✓ Superadmin linked to organization: {org.name}")
            
        except Exception as e:
            print(f"✗ Error creating superadmin/organization: {e}")
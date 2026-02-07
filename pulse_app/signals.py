from django.db.models.signals import post_migrate
from django.dispatch import receiver  # <--- This was missing!
from django.contrib.auth import get_user_model
from django.apps import apps
from dotenv import load_dotenv
import os

load_dotenv()

@receiver(post_migrate)
def create_superadmin(sender, **kwargs):
    # Only run for our specific app to avoid running multiple times
    if sender.name != 'pulse_app':
        return

    User = get_user_model()
    if not User.objects.filter(is_superuser=True).exists():
        try:
            Organisation = apps.get_model('pulse_app', 'Organisation')
            Region = apps.get_model('pulse_app', 'Region') # Need this now
            
            # 1. We must ensure a Region exists first because it's a ForeignKey now
            region_name = os.getenv("DEFAULT_ORG_REGION", "Global")
            region, _ = Region.objects.get_or_create(name=region_name)

            # 2. Update to use 'region' (the ForeignKey) and 'is_firstlogin' (the renamed field)
            org, created = Organisation.objects.get_or_create(
                name=os.getenv("DEFAULT_ORG_NAME", "Default Organization"),
                defaults={
                    'contact_email': os.getenv("ADMIN_EMAIL", "admin@example.com"),
                    'region': region, # Pass the region object here
                    'locality': os.getenv("DEFAULT_ORG_LOCALITY", "Head Office"),
                    'is_active': True,
                }
            )
            
            # 3. Create superadmin with updated field names
            superadmin = User.objects.create_superuser( # Use create_superuser helper
                email=os.getenv("ADMIN_EMAIL", "admin@example.com"),
                password=os.getenv("ADMIN_PASSWORD", "admin123"),
                name=os.getenv("ADMIN_NAME", "Super Admin"),
                organization=org,
                is_active=True,
                is_firstlogin=False, # Use the new name from your table spec
            )
            print(f"✓ Superadmin created: {superadmin.email}")
            
        except Exception as e:
            print(f"✗ Error creating superadmin/organization: {e}")
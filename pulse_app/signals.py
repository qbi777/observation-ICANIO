from django.db.models.signals import post_migrate
from django.dispatch import receiver  # <--- This was missing!
from django.contrib.auth import get_user_model
from django.apps import apps
from dotenv import load_dotenv
import os

load_dotenv()

@receiver(post_migrate)
def create_superadmin(sender, **kwargs):
    
    if sender.name != 'pulse_app':
        return

    User = get_user_model()
    if not User.objects.filter(is_superuser=True).exists():
        try:
            Organisation = apps.get_model('pulse_app', 'Organisation')
            Region = apps.get_model('pulse_app', 'Region')
            Role = apps.get_model('pulse_app', 'Role')
            
            
            region_name = os.getenv("DEFAULT_ORG_REGION", "Global")
            region, _ = Region.objects.get_or_create(name=region_name)

            
            role_name = os.getenv("DEFAULT_ADMIN_ROLE", "Admin")
            role, _ = Role.objects.get_or_create(name=role_name)

            
            org, created = Organisation.objects.get_or_create(
                name=os.getenv("DEFAULT_ORG_NAME", "Default Organization"),
                defaults={
                    'contact_email': os.getenv("ADMIN_EMAIL", "admin@example.com"),
                    'region': region,
                    'locality': os.getenv("DEFAULT_ORG_LOCALITY", "Head Office"),
                    'is_active': True,
                }
            )
            
           
            superadmin = User.objects.create_superuser( 
                email=os.getenv("ADMIN_EMAIL", "admin@example.com"),
                password=os.getenv("ADMIN_PASSWORD", "admin123"),
                first_name=os.getenv("ADMIN_FIRST_NAME", "Super"),
                organization=org,
                role=role,
                is_active=True,
                is_firstlogin=True, 
                reporting_allowed=True
            )
            print(f"✓ Superadmin created: {superadmin.email}")
            
        except Exception as e:
            print(f"✗ Error creating superadmin/organization: {e}")
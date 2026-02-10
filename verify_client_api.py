import os
import django
import sys

# Add project root to path
sys.path.append(r"c:\Users\Administrator\Desktop\django_backend\Pulse-API")

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pulse.settings')
django.setup()

from django.conf import settings
if 'testserver' not in settings.ALLOWED_HOSTS:
    settings.ALLOWED_HOSTS = list(settings.ALLOWED_HOSTS) + ['testserver']

from rest_framework.test import APIClient
from pulse_app.model.user import User
from pulse_app.model.organisation import Organisation
from pulse_app.model.region import Region
from pulse_app.model.client import Client

def run_verification():
    print("🚀 Starting verification...")

    # 1. Setup Data
    print("🛠️ Setting up test data...")
    
    # Create Region
    region, created = Region.objects.get_or_create(
        name="Test Region"
    )
    print(f"Region: {region.name} (ID: {region.id})")

    # Create Org (needs region)
    org, created = Organisation.objects.get_or_create(
        contact_email="testorg@example.com",
        defaults={
            'name': 'Test Org',
            'region': region,
            'locality': 'Test City',
            'is_active': True
        }
    )
    print(f"Organisation: {org.name} (ID: {org.id})")

    # Create User
    # Note: User requires email, unique.
    user_email = "tester_api@example.com"
    try:
        user = User.objects.get(email=user_email)
    except User.DoesNotExist:
        user = User.objects.create_user(
            email=user_email,
            password="password123",
            name='Tester'
        )
        user.organization = org
        user.save()
    
    # Ensure user has org
    if not user.organization:
        user.organization = org
        user.save()
    
    print(f"User: {user.email} (ID: {user.id})")

    # 2. Test Client Creation (Success)
    print("\n🧪 Testing Client Creation (Success Case)...")
    client = APIClient()
    client.force_authenticate(user=user)

    data = {
        "name": "New Client Corp",
        "contact_email": "client_new@example.com",
        "locality": "Tech City",
        "region": str(region.id),
        "managed_by": str(user.id)
    }

    # Clean up if client exists from previous run (by name/email?)
    # Just let it create a new one, ID will be unique.

    response = client.post('/api/v1/clients/', data, format='json')
    
    if response.status_code == 201:
        print("✅ Client creation successful!")
        print(f"Response: {response.data}")
        
        # Verify DB
        new_client = Client.objects.get(id=response.data['id'])
        if new_client.organization == org and new_client.created_by == user and new_client.is_active:
             print("✅ DB Verification passed: Organization and Created_by assigned correctly.")
        else:
             print("❌ DB Verification FAILED!")
             print(f"Expected Org: {org.id}, Got: {new_client.organization_id}")
             print(f"Expected Created By: {user.id}, Got: {new_client.created_by_id}")
    else:
        print(f"❌ Client creation failed: {response.status_code}")
        if hasattr(response, 'data'):
            print(f"Errors: {response.data}")
        else:
            print(f"Response Content: {response.content.decode()}")

    # 3. Test Client Creation (Validation Error)
    print("\n🧪 Testing Client Creation (Validation Error)...")
    data_invalid = {
        "name": "", # Empty name
        "contact_email": "invalid-email"
    }
    response = client.post('/api/v1/clients/', data_invalid, format='json')
    
    if response.status_code == 400:
        print("✅ Validation error caught correctly!")
        if hasattr(response, 'data'):
            print(f"Errors: {response.data}")
        else:
            print(f"Response Content: {response.content.decode()}")
    else:
         print(f"❌ Failed to catch validation error: {response.status_code}")
         if hasattr(response, 'data'):
            print(f"Errors: {response.data}")
         else:
            print(f"Response Content: {response.content.decode()}")

if __name__ == "__main__":
    try:
        run_verification()
    except Exception as e:
        print(f"💥 Error: {e}")
        import traceback
        traceback.print_exc()

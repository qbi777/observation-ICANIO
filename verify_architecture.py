import os
import django
import sys

# Add project root to path
sys.path.append(r"c:\Users\Administrator\Desktop\Pulse_Application\Pulse-API")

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
    print("🚀 Starting verification for Enterprise Architecture...")

    # 1. Setup Data
    print("🛠️ Setting up test data...")
    
    # Create Region
    region, created = Region.objects.get_or_create(name="Test Region")
    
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
    print(f"Organisation: {org.name}")

    # 2. Test Client Creation (Success)
    print("\n🧪 Testing Client Creation (Success Case) - Unauthenticated...")
    client = APIClient()
    # No authentication

    data = {
        "name": "Enterprise Client",
        "contact_email": "enterprise@example.com",
        "locality": "Tech City",
        "region": str(region.id),
        # managed_by is optional? Start with minimal valid data
        # Serializer default logic handles org assignment
    }

    response = client.post('/api/v1/clients/', data, format='json')
    
    print(f"Response Status: {response.status_code}")
    print(f"Response Data: {response.data}")

    if response.status_code == 201:
        if response.data.get('success') is True:
            print("✅ Success flag is True")
        else:
            print(f"❌ Success flag is missing or False: {response.data}")

        if response.data.get('message') == "Client created successfully.":
             print("✅ Standard message received")
        else:
             print(f"❌ Unexpected message: {response.data.get('message')}")

        client_data = response.data.get('data', {})
        if client_data.get('name') == "Enterprise Client":
            print("✅ Client data returned correctly")
        else:
            print("❌ Client data missing")

        # Verify DB
        try:
             client_obj = Client.objects.get(id=client_data['id'])
             print(f"✅ DB Verification passed: Client {client_obj.name} exists.")
        except Client.DoesNotExist:
             print("❌ DB Verification FAILED: Client not found in DB.")

    else:
        print(f"❌ Client creation failed: {response.status_code}")

    # 3. Test Client Creation (Validation Error)
    print("\n🧪 Testing Client Creation (Validation Error)...")
    data_invalid = {
        "name": "", # Empty name
    }
    response = client.post('/api/v1/clients/', data_invalid, format='json')
    
    print(f"Response Status: {response.status_code}")
    print(f"Response Data: {response.data}")
    
    if response.status_code == 400:
        if response.data.get('success') is False:
             print("✅ Success flag is False as expected")
        else:
             print("❌ Success flag should be False")
             
        if 'errors' in response.data:
             print("✅ Errors dictionary present")
        else:
             print("❌ Errors dictionary missing")
    else:
         print(f"❌ Failed to catch validation error correctly: {response.status_code}")

if __name__ == "__main__":
    try:
        run_verification()
    except Exception as e:
        print(f"💥 Error: {e}")
        import traceback
        traceback.print_exc()

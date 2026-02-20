import uuid
from django.core.management.base import BaseCommand
from pulse_app.models import Client, Organisation, User


class Command(BaseCommand):
    help = "Seed default/fake client"

    def handle(self, *args, **kwargs):

        ORGANIZATION_ID = uuid.UUID("0d479f55-8f2a-4ac7-bb1d-54cd9d13ddfb")
        SYSTEM_USER_ID = uuid.UUID("7aaca572-3e4e-4634-b74b-56f7b32e8b47")

        # Fetch related objects
        try:
            organization = Organisation.objects.get(id=ORGANIZATION_ID)
        except Organisation.DoesNotExist:
            self.stdout.write(self.style.ERROR(
                f"❌ Organisation not found: {ORGANIZATION_ID}"
            ))
            return

        try:
            system_user = User.objects.get(id=SYSTEM_USER_ID)
        except User.DoesNotExist:
            self.stdout.write(self.style.ERROR(
                f"❌ System user not found: {SYSTEM_USER_ID}"
            ))
            return

        client, created = Client.objects.get_or_create(
            name="Default Client (System) 02",
            defaults={
                "industry": "System",
                "contact_email": "system@pulse.local",
                "locality": "System",

                "organization": organization,
                "managed_by": system_user,
                "created_by": system_user,
                "updated_by": system_user,

                "is_active": True,
                "is_deleted": False,
            }
        )

        if created:
            self.stdout.write(self.style.SUCCESS(
                f"✅ Default Client created with ID: {client.id}"
            ))
        else:
            self.stdout.write(self.style.WARNING(
                f"⚠️ Default Client already exists with ID: {client.id}"
            ))

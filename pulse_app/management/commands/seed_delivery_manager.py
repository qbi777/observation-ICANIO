import uuid
from django.core.management.base import BaseCommand
from pulse_app.models import User, Role, Organisation


class Command(BaseCommand):
    help = "Seed Delivery Manager system user"

    def handle(self, *args, **kwargs):
        ROLE_ID = uuid.UUID("2b60c8c2-896a-4192-8e69-d3477f4d3c13")
        ORG_ID = uuid.UUID("0d479f55-8f2a-4ac7-bb1d-54cd9d13ddfb")
        SYSTEM_USER_ID = uuid.UUID("7aaca572-3e4e-4634-b74b-56f7b32e8b47")

        role = Role.objects.get(id=ROLE_ID)
        organisation = Organisation.objects.get(id=ORG_ID)
        system_user = User.objects.get(id=SYSTEM_USER_ID)

        user, created = User.objects.get_or_create(
            email="delivery.manager@system.local",
            defaults={
                "first_name": "Delivery",
                "last_name": "Manager (System)",
                #"employee": "DM-SYSTEM-001",
                "organization": organisation,
                "role": role,
                "reporting_to": system_user,
                "is_active": True,
                "is_firstlogin": False,
                "is_deleted": False,
                "created_by": system_user,
                "updated_by": system_user,
            }
        )

        if created:
            self.stdout.write(self.style.SUCCESS(
                f" Delivery Manager user created with ID: {user.id}"
            ))
        else:
            self.stdout.write(self.style.WARNING(
                f" Delivery Manager user already exists with ID: {user.id}"
            ))
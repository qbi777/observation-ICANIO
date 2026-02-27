import uuid
from django.core.management.base import BaseCommand
from pulse_app.models import User, Role, Organisation


class Command(BaseCommand):
    help = "Seed Delivery Manager system user"

    def handle(self, *args, **kwargs):
        ROLE_ID = uuid.UUID("3ab470d2-9a6a-40c3-bfc5-2d2f46e248fb")
        ORG_ID = uuid.UUID("61ea5785-7c96-4c60-a4ae-815232d91c6c")
        SYSTEM_USER_ID = uuid.UUID("2908724a-73f3-4533-931f-312203ca1aba")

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
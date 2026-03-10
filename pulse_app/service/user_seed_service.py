# pulse_app/service/user_seed_service.py
import os
import csv
import logging
from django.conf import settings
from pulse_app.model.user import User
from pulse_app.model.role import Role
from pulse_app.model.organisation import Organisation

from pulse_app.service.organisation_service import validate_org

logger = logging.getLogger(__name__)


class UserSeedService:
    """Service class for seeding users from CSV files"""

    SEEDS_DIR = os.path.join(settings.BASE_DIR, 'pulse_app', 'seeds')

    @classmethod
    def get_system_user(cls):
        """
        Get or create a system user for created_by/updated_by fields
        Returns the superuser or first admin user
        """
        system_user = User.objects.filter(is_superuser=True, is_active=True).first()
        if not system_user:
            system_user = User.objects.filter(is_active=True).first()
        if not system_user:
            logger.warning("No system user found for audit fields")
            return None
        return system_user

    @classmethod
    def get_admin_user(cls, organization_id):
        validate_org(organization_id)
        """
        Get an admin user for the given organization to set as reporting_to

        Args:
            organization_id: UUID of the organization

        Returns:
            User object or None
        """
        try:
            # Get Admin role
            admin_role = Role.objects.filter(
                name__iexact='admin',
                is_deleted=False
            ).first()

            if not admin_role:
                logger.warning("Admin role not found")
                return None

            # Get first active admin user in the organization
            admin_user = User.objects.filter(
                organization_id=organization_id,
                role=admin_role,
                is_active=True,
                is_deleted=False
            ).first()

            if not admin_user:
                logger.warning(f"No admin user found for organization {organization_id}")
                return None

            return admin_user

        except Exception as e:
            logger.error(f"Error getting admin user: {str(e)}")
            return None

    @classmethod
    def seed_delivery_managers(cls, organization_id=None):
        validate_org(organization_id)
        """
        Seed Delivery Manager users from delivery_manager.csv

        Mappings:
        - role_id: Maps to "Delivery Manager" role from roles table
        - organization_id: Maps to provided organization from organisations table
        - reporting_to: Maps to first Admin user_id in the organization from users table

        Args:
            organization_id: UUID of organization. If None, uses first active org.

        Returns:
            dict: Contains success status, inserted/skipped counts, and errors
        """
        file_path = os.path.join(cls.SEEDS_DIR, 'delivery_manager.csv')
        inserted_count = 0
        skipped_count = 0
        errors = []

        if not os.path.exists(file_path):
            logger.warning(f"delivery_manager.csv not found at {file_path}")
            return {
                'success': False,
                'file': 'delivery_manager.csv',
                'inserted': 0,
                'skipped': 0,
                'errors': ['File not found']
            }

        try:
            # Get organization
            if organization_id:
                try:
                    organization = Organisation.objects.get(
                        id=organization_id,
                        is_deleted=False,
                        is_active=True
                    )
                except Organisation.DoesNotExist:
                    return {
                        'success': False,
                        'file': 'delivery_manager.csv',
                        'inserted': 0,
                        'skipped': 0,
                        'errors': [f'Organization with ID {organization_id} not found']
                    }
            else:
                organization = Organisation.objects.filter(
                    is_deleted=False,
                    is_active=True
                ).first()

                if not organization:
                    return {
                        'success': False,
                        'file': 'delivery_manager.csv',
                        'inserted': 0,
                        'skipped': 0,
                        'errors': ['No active organization found']
                    }

            logger.info(f"Using organization: {organization.name} (ID: {organization.id})")

            # Get Delivery Manager role from roles table
            try:
                delivery_manager_role = Role.objects.get(
                    name__iexact='delivery manager',
                    is_deleted=False
                )
                logger.info(f"Found Delivery Manager role (ID: {delivery_manager_role.id})")
            except Role.DoesNotExist:
                return {
                    'success': False,
                    'file': 'delivery_manager.csv',
                    'inserted': 0,
                    'skipped': 0,
                    'errors': ['Delivery Manager role not found in roles table']
                }
            except Role.MultipleObjectsReturned:
                delivery_manager_role = Role.objects.filter(
                    name__iexact='delivery manager',
                    is_deleted=False
                ).first()
                logger.warning("Multiple Delivery Manager roles found, using first one")

            # Get admin user from users table for reporting_to mapping
            admin_user = cls.get_admin_user(organization.id)
            if not admin_user:
                logger.warning(
                    "No admin user found in users table for reporting_to mapping. "
                    "Delivery Managers will be created without reporting_to."
                )

            # Get system user for audit fields
            system_user = cls.get_system_user()

            # Read CSV file
            with open(file_path, 'r', encoding='utf-8') as csvfile:
                reader = csv.DictReader(csvfile)

                required_fields = [
                    'email',
                    'password',
                    'first_name',
                    'last_name',
                    'is_firstlogin',
                    'reporting_allowed'
                ]

                if not all(field in reader.fieldnames for field in required_fields):
                    raise ValueError(
                        f"Missing required fields in delivery_manager.csv. "
                        f"Expected: {required_fields}, "
                        f"Found: {reader.fieldnames}"
                    )

                # Process each row
                for row_num, row in enumerate(reader, start=2):
                    try:
                        email = row.get('email', '').strip().strip('"')
                        password = row.get('password', '').strip()
                        first_name = row.get('first_name', '').strip().strip('"')
                        last_name = row.get('last_name', '').strip().strip('"')

                        is_firstlogin = row.get('is_firstlogin', 'TRUE').strip().upper() == 'TRUE'
                        reporting_allowed = row.get('reporting_allowed', 'TRUE').strip().upper() == 'TRUE'

                        if not email or not password or not first_name or not last_name:
                            error_msg = f"Row {row_num}: Missing required fields"
                            errors.append(error_msg)
                            logger.warning(error_msg)
                            skipped_count += 1
                            continue

                        if User.objects.filter(email=email).exists():
                            logger.debug(f"User {email} already exists, skipping")
                            skipped_count += 1
                            continue

                        # Create user with proper mappings
                        user = User.objects.create(
                            email=email,
                            first_name=first_name,
                            last_name=last_name,
                            organization=organization,  # organization_id
                            role=delivery_manager_role,  # role_id -> Delivery Manager
                            reporting_to=admin_user,  # reporting_to -> Admin user_id
                            is_firstlogin=is_firstlogin,
                            reporting_allowed=reporting_allowed,
                            is_active=True,
                            is_staff=False,
                            is_superuser=False,
                            is_deleted=False,
                            created_by=system_user,
                            updated_by=system_user
                        )

                        user.set_password(password)
                        user.save()

                        inserted_count += 1
                        logger.info(
                            f"✓ Created Delivery Manager: {email} | "
                            f"Role ID: {delivery_manager_role.id} | "
                            f"Org ID: {organization.id} | "
                            f"Reporting To ID: {admin_user.id if admin_user else 'None'} | "
                            f"User ID: {user.id}"
                        )

                    except Exception as row_error:
                        error_msg = f"Row {row_num}: {str(row_error)}"
                        errors.append(error_msg)
                        logger.error(error_msg)
                        skipped_count += 1

        except Exception as file_error:
            logger.error(f"Error reading delivery_manager.csv: {str(file_error)}")
            errors.append(f"File reading error: {str(file_error)}")
            return {
                'success': False,
                'file': 'delivery_manager.csv',
                'inserted': 0,
                'skipped': 0,
                'errors': errors
            }

        return {
            'success': True,
            'file': 'delivery_manager.csv',
            'inserted': inserted_count,
            'skipped': skipped_count,
            'errors': errors if errors else [],
            'organization': {
                'id': str(organization.id),
                'name': organization.name
            },
            'mappings': {
                'role_name': delivery_manager_role.name,
                'role_id': str(delivery_manager_role.id),
                'organization_id': str(organization.id),
                'reporting_to_email': admin_user.email if admin_user else None,
                'reporting_to_id': str(admin_user.id) if admin_user else None
            }
        }
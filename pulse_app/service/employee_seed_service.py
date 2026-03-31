# pulse_app/service/employee_seed_service.py
import os
import csv
import logging
from django.conf import settings
from pulse_app.model.user import User
from pulse_app.model.role import Role
from pulse_app.model.designation_role import Designation
from pulse_app.model.department import Department
from pulse_app.model.organisation import Organisation
from pulse_app.model.personal_profile import PersonalProfile
from pulse_app.model.skill_profile import SkillSet

logger = logging.getLogger(__name__)

from pulse_app.service.organisation_service import validate_org

class EmployeeSeedService:
    """Service class for seeding employees from CSV files"""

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
    def _parse_experience(cls, value, row_num=None):
        """
        Safely parse experience string to float.
        Returns 0.0 for empty / invalid / 'NA' values.
        CSV header is 'Experience' (capital E).
        """
        if not value or str(value).strip().lower() in ('na', '', 'none'):
            return 0.0
        try:
            return float(str(value).strip())
        except ValueError:
            if row_num:
                logger.warning(f"Row {row_num}: Invalid experience value '{value}', defaulting to 0.0")
            return 0.0

    @classmethod
    def seed_employees(cls, organization_id=None):
        """
        Seed Employee users from employee.csv

        Mappings:
        - role_id: Maps to "Employee" role from roles table
        - organization_id: Maps to provided organization from organisations table
        - reporting_to: Maps to Delivery Manager user_id based on first name match
        - designation: Maps to designation from designations table (via PersonalProfile)
        - department: Maps to department from departments table (via PersonalProfile)

        Args:
            organization_id: UUID of organization. If None, uses first active org.

        Returns:
            dict: Contains success status, inserted/skipped counts, and errors

        Seed Employee users from employee.csv

        CSV columns:
            email, password, first_name, last_name,
            designation, reporting_to, department, Experience

        What gets stored where:
            users table          → email, password, first_name, last_name,
                                   organization_id, role_id, reporting_to_id
            personal_profiles    → designation_id, department_id,
                                   employee_id, hire_date
            skillsets            → total_experience  ← from Experience column
        """
        file_path = os.path.join(cls.SEEDS_DIR, 'employee.csv')
        inserted_count = 0
        skipped_count = 0
        errors = []

        if not os.path.exists(file_path):
            logger.warning(f"employee.csv not found at {file_path}")
            return {
                'success': False,
                'file': 'employee.csv',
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
                        'file': 'employee.csv',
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
                        'file': 'employee.csv',
                        'inserted': 0,
                        'skipped': 0,
                        'errors': ['No active organization found']
                    }

            logger.info(f"Using organization: {organization.name} (ID: {organization.id})")

            # Get Employee role from roles table
            try:
                employee_role = Role.objects.get(
                    name__iexact='employee',
                    is_deleted=False
                )
                logger.info(f"Found Employee role (ID: {employee_role.id})")
            except Role.DoesNotExist:
                return {
                    'success': False,
                    'file': 'employee.csv',
                    'inserted': 0,
                    'skipped': 0,
                    'errors': ['Employee role not found in roles table. Please seed roles first.']
                }
            except Role.MultipleObjectsReturned:
                employee_role = Role.objects.filter(
                    name__iexact='employee',
                    is_deleted=False
                ).first()
                logger.warning("Multiple Employee roles found, using first one")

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
                    'designation',
                    'reporting_to',
                    'department',
                    'Experience',
                ]

                if not all(field in reader.fieldnames for field in required_fields):
                    raise ValueError(
                        f"Missing required fields in employee.csv. "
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
                        designation_name = row.get('designation', '').strip()
                        reporting_to_name = row.get('reporting_to', '').strip()
                        department_name = row.get('department', '').strip()

                        experience = (
                                row.get('Experience') or row.get('experience') or ''
                        ).strip()

                        if not email or not password or not first_name :
                            error_msg = f"Row {row_num}: Missing required fields (email, password, first_name, last_name)"
                            errors.append(error_msg)
                            logger.warning(error_msg)
                            skipped_count += 1
                            continue

                        # Check if user already exists
                        if User.objects.filter(email=email).exists():
                            logger.debug(f"User {email} already exists, skipping")
                            skipped_count += 1
                            continue

                        # Get designation by name and organization
                        designation = None
                        if designation_name:
                            designation = Designation.objects.filter(
                                name__iexact=designation_name,
                                organisation_id=organization.id,
                                is_deleted=False
                            ).first()

                            if not designation:
                                error_msg = f"Row {row_num}: Designation '{designation_name}' not found for organization {organization.name}"
                                errors.append(error_msg)
                                logger.warning(error_msg)

                        # Get department by name and organization
                        department = None
                        if department_name:
                            department = Department.objects.filter(
                                name__iexact=department_name,
                                organization_id=organization.id,
                                is_deleted=False
                            ).first()

                            if not department:
                                error_msg = f"Row {row_num}: Department '{department_name}' not found for organization {organization.name}"
                                errors.append(error_msg)
                                logger.warning(error_msg)

                        # Get reporting manager (Delivery Manager) by first name
                        reporting_to_user = None
                        if reporting_to_name:
                            reporting_to_user = User.objects.filter(
                                first_name__iexact=reporting_to_name,
                                organization_id=organization.id,
                                is_active=True,
                                is_deleted=False,
                                reporting_allowed=True  # Only Delivery Managers have this flag
                            ).first()

                            if not reporting_to_user:
                                error_msg = f"Row {row_num}: Reporting manager '{reporting_to_name}' not found. Please seed delivery managers first."
                                errors.append(error_msg)
                                logger.warning(error_msg)

                        # Create user with proper mappings
                        user = User.objects.create(
                            email=email,
                            first_name=first_name,
                            last_name=last_name,
                            organization=organization,  # organization_id mapped
                            role=employee_role,  # role_id -> Employee role
                            reporting_to=reporting_to_user,  # reporting_to -> Delivery Manager user_id
                            is_firstlogin=True,
                            reporting_allowed=False,  # Employees cannot be reporting managers
                            is_active=True,
                            is_staff=False,
                            is_superuser=False,
                            is_deleted=False,
                            created_by=system_user,
                            updated_by=system_user
                        )

                        user.set_password(password)
                        user.save()

                        # Create PersonalProfile with designation and department mapping
                        PersonalProfile.objects.create(
                            user=user,
                            designation=designation,  # designation_id mapped
                            department=department,  # department_id mapped
                            employee_id=f"EMP{str(user.id)[:8].upper()}",
                            hire_date=user.created_at.date(),
                            is_active=True,
                            created_by=system_user,
                            updated_by=system_user
                        )

                        SkillSet.objects.create(
                            user=user,
                            total_experience=(
                                float(experience)
                                if experience and experience.lower() not in ('na', '', 'none')
                                else 0.0
                            ),
                            created_by=system_user,
                            updated_by=system_user
                        )

                        inserted_count += 1
                        logger.info(
                            f"✓ Created Employee: {email} | "
                            f"Role: Employee (ID: {employee_role.id}) | "
                            f"Org ID: {organization.id} | "
                            f"Designation: {designation_name} (ID: {designation.id if designation else 'None'}) | "
                            f"Department: {department_name} (ID: {department.id if department else 'None'}) | "
                            f"Reporting To: {reporting_to_name} (ID: {reporting_to_user.id if reporting_to_user else 'None'}) | "
                            f"User ID: {user.id} | "
                            f"Experience: {experience} yrs | "
                        )

                    except Exception as row_error:
                        error_msg = f"Row {row_num}: {str(row_error)}"
                        errors.append(error_msg)
                        logger.error(error_msg)
                        skipped_count += 1

        except Exception as file_error:
            logger.error(f"Error reading employee.csv: {str(file_error)}")
            errors.append(f"File reading error: {str(file_error)}")
            return {
                'success': False,
                'file': 'employee.csv',
                'inserted': 0,
                'skipped': 0,
                'errors': errors
            }

        return {
            'success': True,
            'file': 'employee.csv',
            'inserted': inserted_count,
            'skipped': skipped_count,
            'errors': errors if errors else []
        }

    @classmethod
    def update_employee_experience(cls, organization_id=None):
        """
        One-time backfill — already seeded users-க்கு experience update பண்ண.
        Django shell-ல ஒரு தடவை மட்டும் run பண்ணு.
        """
        file_path = os.path.join(cls.SEEDS_DIR, 'employee.csv')
        updated_count = 0
        skipped_count = 0
        errors = []

        if not os.path.exists(file_path):
            return {'success': False, 'errors': ['employee.csv not found']}

        system_user = cls.get_system_user()

        try:
            with open(file_path, 'r', encoding='utf-8') as csvfile:
                reader = csv.DictReader(csvfile)

                for row_num, row in enumerate(reader, start=2):
                    try:
                        email = row.get('email', '').strip()
                        experience_raw = (
                                row.get('Experience') or row.get('experience') or '0'
                        ).strip()

                        if not email:
                            skipped_count += 1
                            continue

                        exp_value = cls._parse_experience(experience_raw, row_num)

                        user = User.objects.filter(
                            email=email,
                            is_active=True,
                            is_deleted=False,
                        ).first()

                        if not user:
                            logger.warning(f"Row {row_num}: {email} not found")
                            skipped_count += 1
                            continue

                        skillset, created = SkillSet.objects.get_or_create(
                            user=user,
                            defaults={
                                'total_experience': exp_value,
                                'created_by': system_user,
                                'updated_by': system_user,
                            }
                        )

                        if not created:
                            skillset.total_experience = exp_value
                            skillset.updated_by = system_user
                            skillset.save(update_fields=[
                                'total_experience', 'updated_by', 'updated_at'
                            ])

                        updated_count += 1
                        logger.info(
                            f"✓ {'Created' if created else 'Updated'} SkillSet | "
                            f"{email} → {exp_value} yrs"
                        )

                    except Exception as e:
                        errors.append(f"Row {row_num}: {str(e)}")
                        skipped_count += 1

        except Exception as e:
            return {'success': False, 'errors': [str(e)]}

        logger.info(
            f"update_employee_experience done — "
            f"updated={updated_count}, skipped={skipped_count}"
        )
        return {
            'success': True,
            'updated': updated_count,
            'skipped': skipped_count,
            'errors': errors if errors else []
        }
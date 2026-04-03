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

    # SEPARATE VALIDATION FUNCTION
    @classmethod
    def _validate_row(cls, row, row_num):
        """
                Validate a single CSV row.
                Returns (is_valid: bool, error_msg: str or None)

                Checks:
                - email, password, first_name are present
                - last_name is optional (some employees have empty last_name in CSV)
                """
        email = row.get('email', '').strip().strip('"')
        password = row.get('password', '').strip()
        first_name = row.get('first_name', '').strip().strip('"')

        if not email:
            return False, f"Row {row_num}: email is required"
        if not password:
            return False, f"Row {row_num}: password is required"
        if not first_name:
            return False, f"Row {row_num}: first_name is required"

        return True, None


    # SEPARATE ORGANISATION FETCH FUNCTION
    @classmethod
    def _get_organisation(cls, organization_id):

        """
         Fetch organisation by id or return first active org.
         Returns (organisation, error_dict or None)
        """
        if organization_id:
            try:
                org = Organisation.objects.get(
                    id=organization_id,
                    is_deleted=False,
                    is_active=True
                )
                return org, None
            except Organisation.DoesNotExist:
                return None, {
                'success': False,
                'file': 'employee.csv',
                'inserted': 0,
                'skipped': 0,
                'errors': [f'Organization {organization_id} not found']
            }
        else:
            org = Organisation.objects.filter(
                is_deleted=False,
                is_active=True
            ).first()
            if not org:
                return None, {
                    'success': False,
                    'file': 'employee.csv',
                    'inserted': 0,
                    'skipped': 0,
                    'errors': ['No active organization found']
                }
            return org, None

    # SEPARATE ROLE FETCH FUNCTION
    @classmethod
    def _get_employee_role(cls):
        """
                    Fetch Employee role from DB.
                    Returns (role, error_dict or None)
                    """
        try:
            role = Role.objects.get(name__iexact='employee', is_deleted=False)
            return role, None
        except Role.DoesNotExist:
            return None, {
                'success': False,
                'file': 'employee.csv',
                'inserted': 0,
                'skipped': 0,
                'errors': ['Employee role not found. Please seed roles first.']
            }
        except Role.MultipleObjectsReturned:
            role = Role.objects.filter(
                 name__iexact='employee',
                 is_deleted=False
            ).first()
            logger.warning("Multiple Employee roles found, using first one")
            return role, None

    @classmethod
    def seed_employees(cls, organization_id=None):
        """
        Seed Employee users from employee.csv
        CSV columns:
            email, password, first_name, last_name,
            designation, reporting_to, department, experience

        What gets stored:
            users table       → email, password, name, org, role, reporting_to
            personal_profiles → designation, department, employee_id, hire_date
            skillsets         → total_experience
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
            organization, org_error = cls._get_organisation(organization_id)
            if org_error:
                return org_error
            logger.info(f"Using organization: {organization.name} (ID: {organization.id})")

            employee_role, role_error = cls._get_employee_role()
            if role_error:
                return role_error
            logger.info(f"Found Employee role (ID: {employee_role.id})")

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
                        is_valid, error_msg = cls._validate_row(row, row_num)
                        if not is_valid:
                            errors.append(error_msg)
                            logger.warning(error_msg)
                            skipped_count += 1
                            continue

                        email = row.get('email', '').strip().strip('"')
                        password = row.get('password', '').strip()
                        first_name = row.get('first_name', '').strip().strip('"')
                        last_name = row.get('last_name', '').strip().strip('"')
                        designation_name = row.get('designation', '').strip()
                        reporting_to_name = row.get('reporting_to', '').strip()
                        department_name = row.get('department', '').strip()
                        experience_raw = row.get('experience', '').strip()  # ← FIXED: renamed to experience_raw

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

                        # Parse experience safely
                        exp_value = 0.0
                        if experience_raw and experience_raw.lower() not in ('na', '', 'none'):
                            try:
                                exp_value = float(experience_raw)  # ← FIXED: use experience_raw
                            except ValueError:
                                logger.warning(
                                    f"Row {row_num}: Invalid experience '{experience_raw}', defaulting to 0.0"
                                )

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

                        # FIXED: use exp_value instead of re-parsing experience string
                        SkillSet.objects.create(
                            user=user,
                            total_experience=exp_value,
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
                            f"Experience: {exp_value} yrs"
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
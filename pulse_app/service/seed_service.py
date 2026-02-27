"""
Seed Service for managing master data initialization
Handles loading and inserting CSV data into database tables
"""
import os
import csv
from django.conf import settings
from pulse_app.model.designation_role import Designation
from pulse_app.model.department import Department
from pulse_app.model.role import Role
from pulse_app.model.intern_designation_role import InternDesignationRole
from pulse_app.model.project_types import ProjectType
from pulse_app.model.project_status import ProjectStatus
from pulse_app.model.region import Region
from pulse_app.model.organisation import Organisation
from pulse_app.model.currency import Currency
from pulse_app.model.university import University
from pulse_app.model.degree import Degree
import logging

logger = logging.getLogger(__name__)


class SeedService:
    """Service class for seeding master data from CSV files"""
    
    SEEDS_DIR = os.path.join(settings.BASE_DIR, 'pulse_app', 'seeds')
    
    # Models that need organization mapping
    MODELS_WITH_ORG = {
        Designation,
        InternDesignationRole,
        ProjectType,
        ProjectStatus,
        Department
    }
    @classmethod
    def seed_departments(cls, organizations):
        """
        Seed departments for each organization from departments.csv (no duplicates per org)
        """
        file_path = os.path.join(cls.SEEDS_DIR, 'departments.csv')
        inserted_count = 0
        skipped_count = 0
        errors = []
        if not os.path.exists(file_path):
            logger.warning(f"departments.csv not found at {file_path}")
            return {'success': False, 'file': 'departments.csv', 'inserted': 0, 'skipped': 0, 'errors': ['File not found']}
        try:
            with open(file_path, 'r', encoding='utf-8') as csvfile:
                reader = csv.DictReader(csvfile)
                if reader.fieldnames is None or 'department' not in reader.fieldnames:
                    raise ValueError(f"CSV field 'department' not found in departments.csv. Available fields: {reader.fieldnames}")
                for row_num, row in enumerate(reader, start=2):
                    dept_name = row.get('department', '').strip()
                    if not dept_name:
                        skipped_count += 1
                        continue
                    for org in organizations:
                        exists = Department.objects.filter(
                            name__iexact=dept_name,
                            organization_id=org.id,
                            is_deleted=False
                        ).exists()
                        if exists:
                            skipped_count += 1
                            continue
                        try:
                            Department.objects.create(
                                name=dept_name,
                                organization_id=org.id
                            )
                            inserted_count += 1
                        except Exception as e:
                            errors.append(f"Row {row_num}, Org {org.name}: {str(e)}")
                            skipped_count += 1
        except Exception as e:
            logger.error(f"Error reading departments.csv: {str(e)}")
            errors.append(str(e))
        return {
            'success': True,
            'file': 'departments.csv',
            'inserted': inserted_count,
            'skipped': skipped_count,
            'errors': errors,
            'organizations_count': organizations.count()
        }

    # CSV file configurations
    CSV_FILES = {
        'designation_roles': {
            'model': Designation,
            'file': 'designation_roles.csv',
            'field': 'designation',
            'db_field': 'name',
            'requires_org': True
        },
        'roles': {
            'model': Role,
            'file': 'roles.csv',
            'field': 'role',
            'db_field': 'name',
            'requires_org': False
        },
        'intern_designations': {
            'model': InternDesignationRole,
            'file': 'intern_designation_roles.csv',
            'field': 'Designation',
            'db_field': 'name',
            'requires_org': True
        },
        'project_types': {
            'model': ProjectType,
            'file': 'project_types.csv',
            'field': 'project_type',
            'db_field': 'name',
            'requires_org': True
        },
        'project_status': {
            'model': ProjectStatus,
            'file': 'project_status.csv',
            'field': 'status',
            'db_field': 'name',
            'requires_org': True
        },
        'regions': {
            'model': Region,
            'file': 'regions.csv',
            'field': 'name',
            'db_field': 'name',
            'requires_org': False
        },
        'currencies': {
            'model': Currency,
            'file': 'currencies.csv',
            'field': 'currency_symbol',
            'db_field': 'symbol',
            'requires_org': False
        },
        'universities': {
            'model': University,
            'file': 'universities.csv',
            'field': 'name',
            'db_field': 'name',
            'requires_org': False
        },
        'degrees':{
            'model': Degree,
            'file': 'degrees.csv',
            'field': 'name',
            'db_field': 'name',
            'requires_org': False
        },
    }
    
    @classmethod
    def seed_all_data(cls):
        """
        Seed all master data from CSV files
        
        Returns:
            dict: Contains success status and details of seeding operation
        """
        results = {
            'success': True,
            'message': 'Data seeding completed',
            'details': {}
        }
        
        try:
            # Get all active, non-deleted organizations
            organizations = Organisation.objects.filter(
                is_deleted=False,
                is_active=True
            )
            if not organizations.exists():
                logger.warning("No active organizations found for seeding")
            org_count = organizations.count()
            logger.info(f"Found {org_count} active organization(s) for seeding")

            # Seed departments first
            dept_result = cls.seed_departments(organizations)
            results['details']['departments'] = dept_result

            # Now seed other models
            for key, config in cls.CSV_FILES.items():
                try:
                    if config['requires_org']:
                        # Seed for each organization
                        result = cls._seed_from_csv_with_orgs(config, organizations)
                    else:
                        # Seed without organization mapping
                        result = cls._seed_from_csv(config)
                    results['details'][key] = result
                except Exception as e:
                    logger.error(f"Error seeding {key}: {str(e)}")
                    results['details'][key] = {
                        'success': False,
                        'error': str(e),
                        'inserted': 0,
                        'skipped': 0
                    }
                    results['success'] = False
            # After designations are seeded, map designations to departments
            cls.map_designations_to_departments(organizations)

            return results
        except Exception as e:
            logger.error(f"Error in seed_all_data: {str(e)}")
            return {
                'success': False,
                'message': f'Error during data seeding: {str(e)}',
                'details': {}
            }

    @classmethod
    def map_designations_to_departments(cls, organizations):
        """
        Map designations to departments by department name in CSV and organization
        """
        # Read department mapping from designation_roles.csv
        file_path = os.path.join(cls.SEEDS_DIR, 'designation_roles.csv')
        if not os.path.exists(file_path):
            logger.warning(f"designation_roles.csv not found at {file_path}")
            return
        try:
            with open(file_path, 'r', encoding='utf-8') as csvfile:
                reader = csv.DictReader(csvfile)
                if 'designation' not in reader.fieldnames or 'department' not in reader.fieldnames:
                    logger.warning(f"CSV fields 'designation' and 'department' required in designation_roles.csv. Found: {reader.fieldnames}")
                    return
                for row in reader:
                    designation_name = row.get('designation', '').strip()
                    department_name = row.get('department', '').strip()
                    if not designation_name or not department_name:
                        continue
                    for org in organizations:
                        try:
                            designation = Designation.objects.filter(
                                name__iexact=designation_name,
                                organisation_id=org.id
                            ).first()
                            if not designation:
                                continue
                            dept = Department.objects.filter(
                                name__iexact=department_name,
                                organization_id=org.id,
                                is_deleted=False
                            ).first()
                            if dept and designation.department_id != dept.id:
                                designation.department = dept
                                designation.save(update_fields=['department'])
                        except Exception as e:
                            logger.error(f"Error mapping designation '{designation_name}' to department '{department_name}' for org {org.id}: {str(e)}")
        except Exception as e:
            logger.error(f"Error reading designation_roles.csv for mapping: {str(e)}")
    
    @classmethod
    def _seed_from_csv_with_orgs(cls, config, organizations):
        """
        Load and insert data from CSV file for multiple organizations
        Creates one entry per organization (no duplicates per org)
        
        Args:
            config: Dictionary containing model, file path, and field mappings
            organizations: QuerySet of Organization objects
            
        Returns:
            dict: Contains inserted and skipped count
        """
        model = config['model']
        file_path = os.path.join(cls.SEEDS_DIR, config['file'])
        field_name = config['field']
        db_field = config['db_field']
        
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"CSV file not found: {file_path}")
        
        inserted_count = 0
        skipped_count = 0
        errors = []
        
        try:
            with open(file_path, 'r', encoding='utf-8') as csvfile:
                reader = csv.DictReader(csvfile)
                
                if reader.fieldnames is None or field_name not in reader.fieldnames:
                    raise ValueError(
                        f"CSV field '{field_name}' not found in {config['file']}. "
                        f"Available fields: {reader.fieldnames}"
                    )
                
                for row_num, row in enumerate(reader, start=2):  # start=2 to account for header
                    try:
                        value = row.get(field_name, '').strip()
                        
                        if not value:
                            skipped_count += 1
                            continue
                        
                        # For each organization, create an entry if it doesn't exist
                        for org in organizations:
                            try:
                                # Check if record already exists for this org
                                exists = model.objects.filter(
                                    **{f"{db_field}__iexact": value},
                                    organisation_id=org.id,
                                    is_deleted=False
                                ).exists()
                                
                                if exists:
                                    logger.debug(f"Record '{value}' already exists for org {org.name}")
                                    continue
                                
                                # Create new record with organization
                                model.objects.create(
                                    **{db_field: value},
                                    organisation_id=org.id
                                )
                                inserted_count += 1
                                logger.debug(f"Created '{value}' for org {org.name}")
                                
                            except Exception as org_error:
                                error_msg = f"Row {row_num}, Org {org.name}: {str(org_error)}"
                                errors.append(error_msg)
                                logger.error(error_msg)
                                skipped_count += 1
                        
                    except Exception as e:
                        error_msg = f"Row {row_num}: {str(e)}"
                        errors.append(error_msg)
                        logger.error(error_msg)
                        skipped_count += len(list(organizations))
                        
        except Exception as e:
            logger.error(f"Error reading CSV file {file_path}: {str(e)}")
            raise
        
        return {
            'success': True,
            'file': config['file'],
            'inserted': inserted_count,
            'skipped': skipped_count,
            'errors': errors if errors else [],
            'organizations_count': organizations.count()
        }
    
    @classmethod
    def _seed_from_csv(cls, config):
        """
        Load and insert data from a single CSV file
        
        Args:
            config: Dictionary containing model, file path, and field mappings
            
        Returns:
            dict: Contains inserted and skipped count
        """
        model = config['model']
        file_path = os.path.join(cls.SEEDS_DIR, config['file'])
        field_name = config['field']
        db_field = config['db_field']
        
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"CSV file not found: {file_path}")
        
        inserted_count = 0
        skipped_count = 0
        errors = []
        
        try:
            with open(file_path, 'r', encoding='utf-8') as csvfile:
                reader = csv.DictReader(csvfile)
                
                if reader.fieldnames is None or field_name not in reader.fieldnames:
                    raise ValueError(
                        f"CSV field '{field_name}' not found in {config['file']}. "
                        f"Available fields: {reader.fieldnames}"
                    )
                
                for row_num, row in enumerate(reader, start=2):  # start=2 to account for header
                    try:
                        value = row.get(field_name, '').strip()
                        
                        if not value:
                            skipped_count += 1
                            continue
                        
                        # Check if record already exists
                        # Build filter dynamically based on model fields
                        filter_kwargs = {f"{db_field}__iexact": value}
                        
                        # Only add is_deleted filter if the model has this field
                        if hasattr(model, 'is_deleted') or 'is_deleted' in [f.name for f in model._meta.get_fields()]:
                            filter_kwargs['is_deleted'] = False
                        
                        exists = model.objects.filter(**filter_kwargs).exists()
                        
                        if exists:
                            skipped_count += 1
                            logger.debug(f"Record already exists: {value}")
                            continue
                        
                        # Create new record
                        model.objects.create(**{db_field: value})
                        inserted_count += 1
                        
                    except Exception as e:
                        error_msg = f"Row {row_num}: {str(e)}"
                        errors.append(error_msg)
                        logger.error(error_msg)
                        skipped_count += 1
                        
        except Exception as e:
            logger.error(f"Error reading CSV file {file_path}: {str(e)}")
            raise
        
        return {
            'success': True,
            'file': config['file'],
            'inserted': inserted_count,
            'skipped': skipped_count,
            'errors': errors if errors else []
        }


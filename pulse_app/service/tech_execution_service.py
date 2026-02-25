from datetime import datetime
from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric
from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview


def create_tech_execution_for_project(project, user, year=None):
    """
    Automatically create Tech Execution review rows for a newly created project.
    
    Args:
        project: Project instance
        user: User instance (will be assigned as reviewer/created_by)
        year: Optional year (defaults to current year)
    """
    if year is None:
        year = datetime.now().year

    metrics = TechExecutionMasterMetric.objects.filter(is_deleted=False)
    
    bulk_data = [
        TechExecutionProjectReview(
            project=project,
            master_metric=metric,
            master_metric_name=metric.sub_category,  # Denormalize the name
            reviewer=user,
            created_by=user,
            updated_by=user,
            org_id=project.org_id,  # Assuming project has org_id field
            year=year,
        )
        for metric in metrics
    ]
    
    TechExecutionProjectReview.objects.bulk_create(bulk_data)


def create_tech_execution_for_project_with_month(project, user, month=None, year=None):
    """
    Automatically create Tech Execution review rows with specific month and year.
    
    Args:
        project: Project instance
        user: User instance
        month: Month name (e.g., "January", defaults to current month)
        year: Optional year (defaults to current year)
    """
    if month is None:
        month = datetime.now().strftime("%B")
    
    if year is None:
        year = datetime.now().year

    metrics = TechExecutionMasterMetric.objects.filter(is_deleted=False)
    
    bulk_data = [
        TechExecutionProjectReview(
            project=project,
            master_metric=metric,
            master_metric_name=metric.sub_category,
            month=month,
            year=year,
            reviewer=user,
            created_by=user,
            updated_by=user,
            org_id=project.org_id,
        )
        for metric in metrics
    ]
    
    TechExecutionProjectReview.objects.bulk_create(bulk_data)
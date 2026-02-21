from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric
from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview


def create_tech_execution_for_project(project, user):
    """
    Automatically create Tech Execution review rows
    for a newly created project.
    """

    metrics = TechExecutionMasterMetric.objects.filter(is_deleted=False)

    bulk_data = [
        TechExecutionProjectReview(
            project=project,
            master_metric=metric,
            reviewer=user
        )
        for metric in metrics
    ]

    TechExecutionProjectReview.objects.bulk_create(bulk_data)
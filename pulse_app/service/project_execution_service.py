# Wrong: from pulse_app.models import ...  (there is no top-level models.py)
# Correct: import from individual model files, matching the pattern used everywhere else

from pulse_app.model.project_execution_models import (
    ProjectExecutionCategory,
    ProjectExecutionOutcome,
    ProjectExecutionSubOutcome,
    ProjectExecutionReview,
)


def initialize_project_execution(project):
    """
    Seed ProjectExecutionReview rows for a project based on current
    Category → Outcome → SubOutcome master data.
    Called once when a review cycle is first initialized.
    """
    categories = ProjectExecutionCategory.objects.filter(is_deleted=False)

    for category in categories:
        outcomes = category.outcomes.filter(is_deleted=False)

        for outcome in outcomes:
            sub_outcomes = outcome.sub_outcomes.filter(is_deleted=False)

            if sub_outcomes.exists():
                for sub in sub_outcomes:
                    ProjectExecutionReview.objects.create(
                        project=project,
                        category=category,
                        outcome=outcome,
                        sub_outcome=sub,
                    )
            else:
                ProjectExecutionReview.objects.create(
                    project=project,
                    category=category,
                    outcome=outcome,
                )
from pulse_app.models import (
    ProjectExecutionCategory,
    ProjectExecutionOutcome,
    ProjectExecutionSubOutcome,
    ProjectExecutionReview
)


def initialize_project_execution(project):

    categories = ProjectExecutionCategory.objects.filter(is_deleted=False)

    for category in categories:

        outcomes = category.outcomes.filter(is_deleted=False)

        for outcome in outcomes:

            sub_outcomes = outcome.sub_outcomes.filter(is_deleted=False)

            # If sub outcomes exist → create for each
            if sub_outcomes.exists():

                for sub in sub_outcomes:
                    ProjectExecutionReview.objects.create(
                        project=project,
                        category=category,
                        outcome=outcome,
                        sub_outcome=sub
                    )

            else:
                # No sub outcome → create only outcome level row
                ProjectExecutionReview.objects.create(
                    project=project,
                    category=category,
                    outcome=outcome
                )
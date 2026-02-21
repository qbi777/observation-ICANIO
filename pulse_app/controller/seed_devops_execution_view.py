"""
pulse_app/views/seed_devops_execution_view.py

Wire up in urls.py:

    from pulse_app.views.seed_devops_execution_view import SeedDevOpsExecutionView

    urlpatterns = [
        ...
        path("api/seed/devops-execution/", SeedDevOpsExecutionView.as_view(), name="seed_devops_execution"),
    ]

Trigger:
    POST /api/seed/devops-execution/
"""

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from pulse_app.management.commands.seed_devops_execution_csv import run_seed


class SeedDevOpsExecutionView(APIView):
    """
    POST /api/seed/devops-execution/

    Seeds DevOps Checklist & Review tables from the CSV.
    Idempotent — safe to call multiple times (uses get_or_create throughout).
    """

    # Uncomment to restrict access in production:
    # permission_classes = [IsAuthenticated, IsAdminUser]

    def post(self, request, *args, **kwargs):
        logs = []

        try:
            summary = run_seed(logger=lambda msg: logs.append(msg))
        except FileNotFoundError as e:
            return Response(
                {"error": f"CSV file not found: {str(e)}", "logs": logs},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        except Exception as e:
            return Response(
                {"error": str(e), "logs": logs},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            {
                "message": "DevOps Execution seed completed successfully.",
                "summary": summary,
                "logs":    logs,
            },
            status=status.HTTP_200_OK,
        )
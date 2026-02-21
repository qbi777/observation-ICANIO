"""
pulse_app/views/seed_project_execution_view.py

Wire up in urls.py:

    from pulse_app.views.seed_project_execution_view import SeedProjectExecutionView

    urlpatterns = [
        ...
        path("api/seed/project-execution/", SeedProjectExecutionView.as_view(), name="seed_project_execution"),
    ]

Trigger:
    POST /api/seed/project-execution/
"""

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from pulse_app.management.commands.seed_project_execution_csv import run_seed


class SeedProjectExecutionView(APIView):
    """
    POST /api/seed/project-execution/

    Seeds ProjectExecution tables from the CSV.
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
                "message": "Project Execution seed completed successfully.",
                "summary": summary,
                "logs":    logs,
            },
            status=status.HTTP_200_OK,
        )
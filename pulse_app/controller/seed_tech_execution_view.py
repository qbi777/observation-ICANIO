"""
pulse_app/controller/seed_tech_execution_view.py

Wire this up in your urls.py:

    from pulse_app.views.seed_tech_execution_view import SeedTechExecutionView

    urlpatterns = [
        ...
        path("api/seed/tech-execution/", SeedTechExecutionView.as_view(), name="seed_tech_execution"),
    ]

Trigger:
    POST /api/seed/tech-execution/
    (no body required; add auth middleware / permission class as needed)
"""

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

# Import the core seed function from the management command
from pulse_app.management.commands.seed_tech_execution_csv import run_seed


class SeedTechExecutionView(APIView):
    """
    POST /api/seed/tech-execution/

    Seeds the TechExecution tables from the CSV file.
    Idempotent – safe to call multiple times (uses get_or_create).
    """

    # Uncomment and configure appropriate permissions for production:
    # permission_classes = [IsAuthenticated, IsAdminUser]

    def post(self, request, *args, **kwargs):
        logs = []

        try:
            summary = run_seed(logger=lambda msg: logs.append(msg))
        except FileNotFoundError as e:
            return Response(
                {"error": f"CSV file not found: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        except Exception as e:
            return Response(
                {"error": str(e), "logs": logs},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            {
                "message": "Tech Execution seed completed successfully.",
                "summary": summary,
                "logs":    logs,
            },
            status=status.HTTP_200_OK,
        )
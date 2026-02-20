"""
pulse_app/controller/sync_devops_execution.py

POST /api/v1/sync/devops-execution
"""

import csv
import os

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pulse_app.model.devops_models import Checklist

CSV_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "seeds",
    "devops_execution.csv",
)


def parse_devops_csv():
    checklist_data    = {}
    current_checklist = None
    current_scores    = 10.0

    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            checklist_name = row.get("Checklist", "").strip()
            audit_item     = row.get("Audit Item", "").strip()
            scores_raw     = row.get("Scores", "").strip()

            if not audit_item or audit_item.lower() == "total score":
                continue

            if checklist_name:
                current_checklist = checklist_name

            if scores_raw and scores_raw not in ("", "-"):
                try:
                    current_scores = float(scores_raw)
                except ValueError:
                    current_scores = 10.0

            if not current_checklist:
                continue

            if current_checklist not in checklist_data:
                checklist_data[current_checklist] = {
                    "scores":      current_scores,
                    "audit_items": []
                }

            checklist_data[current_checklist]["audit_items"].append(audit_item)

    return checklist_data


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def sync_devops_execution(request):
    """
    Syncs devops_execution.csv → Checklist (devops_checklist) master table.
    New audit_items are auto-created per project on next GET call.
    """
    try:
        checklist_data = parse_devops_csv()
    except FileNotFoundError:
        return Response({"success": False, "error": "devops_execution.csv not found in seeds folder."}, status=500)

    stats = {
        "checklists":        {"created": 0, "updated": 0},
        "audit_items_in_csv": 0,
    }

    for name, meta in checklist_data.items():
        scores = meta["scores"]
        stats["audit_items_in_csv"] += len(meta["audit_items"])

        obj, created = Checklist.objects.get_or_create(
            checklist=name,
            defaults={"scores": scores, "is_deleted": False}
        )
        if not created:
            obj.scores = scores
            obj.save(update_fields=["scores", "updated_at"])
        stats["checklists"]["created" if created else "updated"] += 1

    return Response({
        "success": True,
        "message": (
            "DevOps Execution master tables synced successfully. "
            "New audit items will be auto-created per project on next GET call."
        ),
        "stats": stats,
    })
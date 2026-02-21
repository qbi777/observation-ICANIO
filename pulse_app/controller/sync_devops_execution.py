"""
pulse_app/controller/sync_devops_execution.py
POST /api/v1/sync/devops-execution

Also corrects any wrong org_id in existing rows to match the Organisation table.
"""

import csv
import os

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pulse_app.model.devops_models import Checklist
from pulse_app.model.organisation import Organisation

CSV_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "seeds",
    "devops_execution.csv",
)


def get_org_id():
    org = Organisation.objects.filter(is_deleted=False).first()
    if not org:
        raise ValueError("No active organisation found in the database.")
    return org.id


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
    try:
        org_id = get_org_id()
    except ValueError as e:
        return Response({"success": False, "error": str(e)}, status=400)

    try:
        checklist_data = parse_devops_csv()
    except FileNotFoundError:
        return Response(
            {"success": False, "error": "devops_execution.csv not found in seeds folder."},
            status=500
        )

    stats = {
        "checklists":         {"created": 0, "updated": 0, "org_id_fixed": 0},
        "audit_items_in_csv": 0,
    }

    # ── Fix wrong org_id on ALL existing checklist rows first ─────────────────
    fixed = Checklist.objects.exclude(org_id=org_id).update(org_id=org_id)
    stats["checklists"]["org_id_fixed"] += fixed

    # ── Sync checklists ───────────────────────────────────────────────────────
    for name, meta in checklist_data.items():
        scores = meta["scores"]
        stats["audit_items_in_csv"] += len(meta["audit_items"])

        existing = Checklist.objects.filter(checklist=name).first()
        if existing:
            existing.scores = scores
            existing.save(update_fields=["scores", "updated_at"])
            stats["checklists"]["updated"] += 1
        else:
            Checklist.objects.create(
                checklist=name,
                org_id=org_id,
                scores=scores,
                is_deleted=False
            )
            stats["checklists"]["created"] += 1

    return Response({
        "success": True,
        "org_id":  str(org_id),
        "message": (
            "DevOps Execution master tables synced and org_id corrected successfully. "
            "New audit items will be auto-created per project on next GET call."
        ),
        "stats": stats,
    })
# pulse_app/controller/sync_devops_execution.py
"""
POST /api/v1/sync/devops-execution

CSV columns:
  Checklist   → Checklist.checklist  (master category name)
  Audit Item  → DevOpsAuditItemMaster.audit_item
  Scores      → Checklist.scores     (max score — only on first row of each group)

NOT seeded (reviewer fills via PUT):
  Status, Actual Score, Comments

Flow:
  sync  → seeds Checklist + DevOpsAuditItemMaster only (NO project, NO review rows)
  GET   → initialize_devops_execution_reviews reads DevOpsAuditItemMaster
          and creates DevOpsReview rows for that specific project + month + year
"""

import csv
import os

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pulse_app.model.devops_models import Checklist, DevOpsReview
from pulse_app.model.devops_models import DevOpsAuditItemMaster
from pulse_app.model.organisation import Organisation

CSV_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "seeds",
    "devops_execution.csv",
)


def get_org_id():
    org = Organisation.objects.filter(is_deleted=False).first()
    if not org:
        raise ValueError("No active organisation found.")
    return org.id


def parse_devops_csv():
    rows              = []
    current_checklist = None
    current_scores    = 10.0

    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            checklist_name = row.get("Checklist", "").strip()
            audit_item     = row.get("Audit Item", "").strip()
            scores_raw     = row.get("Scores", "").strip()

            if not checklist_name or not audit_item:
                continue
            if audit_item.lower() in ("total score", "actual", ""):
                continue

            # New checklist group — pick up score from first row
            if checklist_name != current_checklist:
                current_checklist = checklist_name
                if scores_raw and scores_raw.replace(".", "").isdigit():
                    current_scores = float(scores_raw)
            elif scores_raw and scores_raw.replace(".", "").isdigit():
                current_scores = float(scores_raw)

            rows.append({
                "checklist_name": current_checklist,
                "scores":         current_scores,
                "audit_item":     audit_item,
            })

    return rows


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def sync_devops_execution(request):
    try:
        rows = parse_devops_csv()
    except FileNotFoundError:
        return Response(
            {"success": False, "error": "devops_execution.csv not found in seeds/"},
            status=500
        )

    try:
        org_id = get_org_id()
    except ValueError as e:
        return Response({"success": False, "error": str(e)}, status=500)

    # Fix any wrong org_id on existing rows
    Checklist.objects.exclude(org_id=org_id).update(org_id=org_id)
    DevOpsAuditItemMaster.objects.exclude(org_id=org_id).update(org_id=org_id)

    stats = {
        "checklists":  {"created": 0, "updated": 0},
        "audit_items": {"created": 0, "updated": 0},
    }

    checklist_map = {}

    # ── Step 1: Unique checklists with their scores ───────────────────────────
    seen = {}
    for r in rows:
        if r["checklist_name"] not in seen:
            seen[r["checklist_name"]] = r["scores"]

    # ── Step 2: Upsert Checklist master rows ─────────────────────────────────
    for name, scores in seen.items():
        obj = Checklist.objects.filter(org_id=org_id, checklist=name).first()
        if obj:
            obj.scores = scores
            obj.org_id = org_id
            obj.save(update_fields=["scores", "org_id", "updated_at"])
            stats["checklists"]["updated"] += 1
        else:
            obj = Checklist.objects.create(
                org_id=org_id,
                checklist=name,
                scores=scores,
                is_deleted=False,
            )
            stats["checklists"]["created"] += 1
        checklist_map[name] = obj

    # ── Step 3: Upsert DevOpsAuditItemMaster (NO project, NO review rows) ────
    for r in rows:
        checklist_obj = checklist_map[r["checklist_name"]]

        obj, created = DevOpsAuditItemMaster.objects.get_or_create(
            checklist=checklist_obj,
            audit_item=r["audit_item"],
            defaults={
                "org_id":    org_id,
                "is_deleted": False,
            }
        )
        if created:
            stats["audit_items"]["created"] += 1
        else:
            if obj.org_id != org_id:
                obj.org_id = org_id
                obj.save(update_fields=["org_id", "updated_at"])
            stats["audit_items"]["updated"] += 1

    return Response({
        "success": True,
        "org_id":  str(org_id),
        "message": "DevOps Execution synced successfully.",
        "stats":   stats,
        "note": (
            "Only Checklist and DevOpsAuditItemMaster are seeded. "
            "DevOpsReview rows (with project_id) are created only when "
            "a project's review GET is triggered."
        ),
    })
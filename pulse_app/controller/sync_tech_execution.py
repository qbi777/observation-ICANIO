"""
pulse_app/controller/sync_tech_execution.py

POST /api/v1/sync/tech-execution
"""

import csv
import os
from decimal import Decimal, InvalidOperation

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pulse_app.model.tech_execution_master_category import TechExecutionMasterCategory
from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric

CSV_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "seeds",
    "tech_execution.csv",
)


def to_decimal(value, default=Decimal("0")):
    try:
        return Decimal(str(value).replace("%", "").strip())
    except (InvalidOperation, ValueError):
        return default


def parse_tech_csv():
    rows = []
    current_category = None

    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            cat          = row.get("Category", "").strip()
            sub          = row.get("Sub Category", "").strip()
            weight_raw   = row.get("Weight (%)", "0").strip()
            criteria_raw = row.get("Scoring Criteria (0-5)", "0").strip()

            if not sub:
                continue
            if cat:
                current_category = cat
            if not current_category:
                continue

            rows.append({
                "category": current_category,
                "sub":      sub,
                "weight":   to_decimal(weight_raw),
                "criteria": int(criteria_raw) if criteria_raw.isdigit() else 0,
            })

    return rows


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def sync_tech_execution(request):
    """
    Syncs tech_execution.csv → TechExecutionMasterCategory + TechExecutionMasterMetric
    """
    try:
        rows = parse_tech_csv()
    except FileNotFoundError:
        return Response({"success": False, "error": "tech_execution.csv not found in seeds folder."}, status=500)

    stats = {
        "categories": {"created": 0, "updated": 0},
        "metrics":    {"created": 0, "updated": 0},
    }

    category_names = list(dict.fromkeys(r["category"] for r in rows))
    category_map   = {}

    for name in category_names:
        obj, created = TechExecutionMasterCategory.objects.get_or_create(
            name=name,
            defaults={"is_deleted": False}
        )
        stats["categories"]["created" if created else "updated"] += 1
        category_map[name] = obj

    for r in rows:
        cat_obj = category_map[r["category"]]
        obj, created = TechExecutionMasterMetric.objects.get_or_create(
            category=cat_obj,
            sub_category=r["sub"],
            defaults={
                "metric_percentage": r["weight"],
                "weight_percentage": 0,
                "scoring_criteria":  r["criteria"],
            }
        )
        if not created:
            obj.metric_percentage = r["weight"]
            obj.scoring_criteria  = r["criteria"]
            obj.save(update_fields=["metric_percentage", "scoring_criteria", "updated_at"])
        stats["metrics"]["created" if created else "updated"] += 1

    return Response({
        "success": True,
        "message": "Tech Execution master tables synced successfully.",
        "stats":   stats,
    })
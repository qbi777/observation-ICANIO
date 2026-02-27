# pulse_app/controller/sync_tech_execution.py
"""
POST /api/v1/sync/tech-execution

CSV columns used:
  Category      → TechExecutionMasterCategory.name
  Sub Category  → TechExecutionMasterMetric.sub_category
  Metric        → TechExecutionMasterMetric.metric_percentage  (e.g. "10%")

NOT seeded from CSV (user fills manually):
  weight_percentage  → saved as 0
  scoring_criteria   → saved as 0
  score              → saved as 0
"""

import csv
import os
from decimal import Decimal, InvalidOperation

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pulse_app.model.tech_execution_master_category import TechExecutionMasterCategory
from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric
from pulse_app.model.organisation import Organisation

CSV_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "seeds",
    "tech_execution.csv",
)


def get_org_id():
    org = Organisation.objects.filter(is_deleted=False).first()
    if not org:
        raise ValueError("No active organisation found.")
    return org.id


def to_decimal(value, default=Decimal("0")):
    try:
        cleaned = str(value).replace("%", "").strip()
        if not cleaned:
            return default
        return Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return default


def parse_tech_csv():
    rows = []
    current_category = None

    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            cat        = row.get("Category", "").strip()
            sub        = row.get("Sub Category", "").strip()
            metric_raw = row.get("Metric", "").strip()   # ← "10%", "5%" etc.

            # Skip summary/footer rows (no sub_category)
            if not sub:
                continue

            # Carry forward category name when blank
            if cat:
                current_category = cat
            if not current_category:
                continue

            rows.append({
                "category":          current_category,
                "sub_category":      sub,
                "metric_percentage": to_decimal(metric_raw),   # from CSV "Metric" col
                # weight_percentage and scoring_criteria are left to user — seed as 0
                "weight_percentage": 0,
                "scoring_criteria":  0,
            })

    return rows


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def sync_tech_execution(request):
    try:
        rows = parse_tech_csv()
    except FileNotFoundError:
        return Response({"success": False, "error": "tech_execution.csv not found in seeds/"}, status=500)

    try:
        org_id = get_org_id()
    except ValueError as e:
        return Response({"success": False, "error": str(e)}, status=500)

    # Fix any existing rows that have wrong/null org_id
    TechExecutionMasterCategory.objects.exclude(org_id=org_id).update(org_id=org_id)
    TechExecutionMasterMetric.objects.exclude(org_id=org_id).update(org_id=org_id)

    stats = {
        "categories": {"created": 0, "updated": 0},
        "metrics":    {"created": 0, "updated": 0},
    }

    # ── Categories ────────────────────────────────────────────────────────────
    category_names = list(dict.fromkeys(r["category"] for r in rows))
    category_map   = {}

    for name in category_names:
        obj = TechExecutionMasterCategory.objects.filter(name=name).first()
        if obj:
            if obj.org_id != org_id:
                obj.org_id = org_id
                obj.save(update_fields=["org_id", "updated_at"])
            stats["categories"]["updated"] += 1
        else:
            obj = TechExecutionMasterCategory.objects.create(
                name=name,
                org_id=org_id,
                is_deleted=False,
            )
            stats["categories"]["created"] += 1
        category_map[name] = obj

    # ── Metrics ───────────────────────────────────────────────────────────────
    for r in rows:
        cat_obj = category_map[r["category"]]

        existing = TechExecutionMasterMetric.objects.filter(
            category=cat_obj,
            sub_category=r["sub_category"],
        ).first()

        if existing:
            # Only update metric_percentage from CSV — never overwrite user-set fields
            existing.metric_percentage = r["metric_percentage"]
            existing.org_id = org_id
            existing.save(update_fields=["metric_percentage", "org_id", "updated_at"])
            stats["metrics"]["updated"] += 1
        else:
            TechExecutionMasterMetric.objects.create(
                category=cat_obj,
                sub_category=r["sub_category"],
                org_id=org_id,
                metric_percentage=r["metric_percentage"],
                weight_percentage=0,   # user fills this
                scoring_criteria=0,    # user fills this
                is_deleted=False,
            )
            stats["metrics"]["created"] += 1

    return Response({
        "success": True,
        "org_id":  str(org_id),
        "message": "Tech Execution synced successfully.",
        "stats":   stats,
        "note":    "weight_percentage and scoring_criteria are left as 0 for user to fill manually.",
    })
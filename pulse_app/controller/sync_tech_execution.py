"""
pulse_app/controller/sync_tech_execution.py
POST /api/v1/sync/tech-execution

Also corrects any wrong org_id in existing rows to match the Organisation table.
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
        raise ValueError("No active organisation found in the database.")
    return org.id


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
    try:
        org_id = get_org_id()
    except ValueError as e:
        return Response({"success": False, "error": str(e)}, status=400)

    try:
        rows = parse_tech_csv()
    except FileNotFoundError:
        return Response(
            {"success": False, "error": "tech_execution.csv not found in seeds folder."},
            status=500
        )

    stats = {
        "categories": {"created": 0, "updated": 0, "org_id_fixed": 0},
        "metrics":    {"created": 0, "updated": 0, "org_id_fixed": 0},
    }

    # ── Fix wrong org_id on ALL existing category rows first ─────────────────
    wrong_cats = TechExecutionMasterCategory.objects.exclude(org_id=org_id)
    if wrong_cats.exists():
        fixed = wrong_cats.update(org_id=org_id)
        stats["categories"]["org_id_fixed"] += fixed

    # ── Fix wrong org_id on ALL existing metric rows first ───────────────────
    wrong_metrics = TechExecutionMasterMetric.objects.exclude(org_id=org_id)
    if wrong_metrics.exists():
        fixed = wrong_metrics.update(org_id=org_id)
        stats["metrics"]["org_id_fixed"] += fixed

    # ── Categories ────────────────────────────────────────────────────────────
    category_names = list(dict.fromkeys(r["category"] for r in rows))
    category_map   = {}

    for name in category_names:
        existing = TechExecutionMasterCategory.objects.filter(name=name).first()
        if existing:
            existing.save(update_fields=["updated_at"])
            stats["categories"]["updated"] += 1
            category_map[name] = existing
        else:
            obj = TechExecutionMasterCategory.objects.create(
                name=name,
                org_id=org_id,
                is_deleted=False
            )
            stats["categories"]["created"] += 1
            category_map[name] = obj

    # ── Metrics ───────────────────────────────────────────────────────────────
    for r in rows:
        cat_obj  = category_map[r["category"]]
        existing = TechExecutionMasterMetric.objects.filter(
            category=cat_obj,
            sub_category=r["sub"]
        ).first()

        if existing:
            existing.metric_percentage = r["weight"]
            existing.scoring_criteria  = r["criteria"]
            existing.save(update_fields=["metric_percentage", "scoring_criteria", "updated_at"])
            stats["metrics"]["updated"] += 1
        else:
            TechExecutionMasterMetric.objects.create(
                category=cat_obj,
                sub_category=r["sub"],
                org_id=org_id,
                metric_percentage=r["weight"],
                weight_percentage=0,
                scoring_criteria=r["criteria"],
                is_deleted=False
            )
            stats["metrics"]["created"] += 1

    return Response({
        "success": True,
        "org_id":  str(org_id),
        "message": "Tech Execution master tables synced and org_id corrected successfully.",
        "stats":   stats,
    })
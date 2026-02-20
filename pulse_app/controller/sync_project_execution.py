"""
pulse_app/controller/sync_project_execution.py

POST /api/v1/sync/project-execution
"""

import csv
import os
from decimal import Decimal, InvalidOperation

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pulse_app.model.project_execution_models import (
    ProjectExecutionCategory,
    ProjectExecutionOutcome,
    ProjectExecutionSubOutcome,
)

CSV_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "seeds",
    "project_execution.csv",
)

# org_id is required by the model — reuse from existing rows or fall back to this
FALLBACK_ORG_ID = "0d479f55-8f2a-4ac7-bb1d-54cd9d13ddfb"


def to_decimal(value, default=Decimal("0")):
    try:
        cleaned = str(value).replace("%", "").strip()
        if cleaned in ("", "-"):
            return default
        return Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return default


def parse_project_csv():
    rows              = []
    current_checklist = None
    category_weights  = {}

    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            checklist   = row.get("Checklist", "").strip()
            outcome     = row.get("Outcome", "").strip()
            sub_outcome = row.get("Sub-Outcome", "").strip()
            weightage   = row.get("Weightage", "").strip()
            breakup     = row.get("Weightage Breakup", "").strip()

            if not checklist and not outcome:
                continue

            if checklist and not outcome:
                current_checklist = checklist
                category_weights[checklist] = to_decimal(weightage)
                continue

            if checklist:
                current_checklist = checklist
            if not current_checklist or not outcome:
                continue

            rows.append({
                "checklist":   current_checklist,
                "outcome":     outcome,
                "sub_outcome": sub_outcome or None,
                "breakup":     to_decimal(breakup),
            })

    return rows, category_weights


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def sync_project_execution(request):
    """
    Syncs project_execution.csv ->
      ProjectExecutionCategory + ProjectExecutionOutcome + ProjectExecutionSubOutcome
    org_id is inherited from existing category rows, or falls back to FALLBACK_ORG_ID.
    """
    try:
        rows, category_weights = parse_project_csv()
    except FileNotFoundError:
        return Response({"success": False, "error": "project_execution.csv not found in seeds folder."}, status=500)

    stats = {
        "categories":   {"created": 0, "updated": 0},
        "outcomes":     {"created": 0, "updated": 0},
        "sub_outcomes": {"created": 0, "updated": 0},
    }

    # Compute outcome weights (sum of breakups per outcome)
    outcome_weights = {}
    for r in rows:
        key = (r["checklist"], r["outcome"])
        outcome_weights[key] = outcome_weights.get(key, Decimal("0")) + r["breakup"]

    # ── Categories ────────────────────────────────────────────────────────────
    category_names = list(dict.fromkeys(r["checklist"] for r in rows))
    category_map   = {}

    for name in category_names:
        weight = category_weights.get(name, Decimal("0"))

        existing = ProjectExecutionCategory.objects.filter(name=name).first()
        if existing:
            existing.weight_percentage = weight
            existing.save(update_fields=["weight_percentage", "updated_at"])
            stats["categories"]["updated"] += 1
            category_map[name] = existing
        else:
            obj = ProjectExecutionCategory.objects.create(
                name=name,
                org_id=FALLBACK_ORG_ID,
                weight_percentage=weight,
                is_deleted=False
            )
            stats["categories"]["created"] += 1
            category_map[name] = obj

    # ── Outcomes ──────────────────────────────────────────────────────────────
    outcome_keys = list(dict.fromkeys((r["checklist"], r["outcome"]) for r in rows))
    outcome_map  = {}

    for (checklist, outcome_name) in outcome_keys:
        cat_obj = category_map[checklist]
        weight  = outcome_weights.get((checklist, outcome_name), Decimal("0"))
        # Inherit org_id from parent category
        org_id  = cat_obj.org_id

        existing = ProjectExecutionOutcome.objects.filter(
            category=cat_obj,
            name=outcome_name
        ).first()
        if existing:
            existing.weight_percentage = weight
            existing.save(update_fields=["weight_percentage", "updated_at"])
            stats["outcomes"]["updated"] += 1
            outcome_map[(checklist, outcome_name)] = existing
        else:
            obj = ProjectExecutionOutcome.objects.create(
                category=cat_obj,
                name=outcome_name,
                org_id=org_id,
                weight_percentage=weight,
                is_deleted=False
            )
            stats["outcomes"]["created"] += 1
            outcome_map[(checklist, outcome_name)] = obj

    # ── Sub Outcomes ──────────────────────────────────────────────────────────
    seen_subs = list(dict.fromkeys(
        (r["checklist"], r["outcome"], r["sub_outcome"])
        for r in rows if r["sub_outcome"]
    ))

    for (checklist, outcome_name, sub_name) in seen_subs:
        outcome_obj = outcome_map[(checklist, outcome_name)]
        # Inherit org_id from parent outcome
        org_id = outcome_obj.org_id
        weight = next(
            (r["breakup"] for r in rows
             if r["checklist"] == checklist
             and r["outcome"] == outcome_name
             and r["sub_outcome"] == sub_name),
            Decimal("0")
        )

        existing = ProjectExecutionSubOutcome.objects.filter(
            outcome=outcome_obj,
            name=sub_name
        ).first()
        if existing:
            existing.weight_percentage = weight
            existing.save(update_fields=["weight_percentage", "updated_at"])
            stats["sub_outcomes"]["updated"] += 1
        else:
            ProjectExecutionSubOutcome.objects.create(
                outcome=outcome_obj,
                name=sub_name,
                org_id=org_id,
                weight_percentage=weight,
                is_deleted=False
            )
            stats["sub_outcomes"]["created"] += 1

    return Response({
        "success": True,
        "message": "Project Execution master tables synced successfully.",
        "stats":   stats,
    })
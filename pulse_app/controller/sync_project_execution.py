"""
pulse_app/controller/sync_project_execution.py
POST /api/v1/sync/project-execution

Also corrects any wrong org_id in existing rows to match the Organisation table.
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
from pulse_app.model.organisation import Organisation

CSV_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "seeds",
    "project_execution.csv",
)


def get_org_id():
    org = Organisation.objects.filter(is_deleted=False).first()
    if not org:
        raise ValueError("No active organisation found in the database.")
    return org.id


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
    try:
        org_id = get_org_id()
    except ValueError as e:
        return Response({"success": False, "error": str(e)}, status=400)

    try:
        rows, category_weights = parse_project_csv()
    except FileNotFoundError:
        return Response(
            {"success": False, "error": "project_execution.csv not found in seeds folder."},
            status=500
        )

    stats = {
        "categories":   {"created": 0, "updated": 0, "org_id_fixed": 0},
        "outcomes":     {"created": 0, "updated": 0, "org_id_fixed": 0},
        "sub_outcomes": {"created": 0, "updated": 0, "org_id_fixed": 0},
    }

    # ── Fix wrong org_id on ALL existing rows first ───────────────────────────
    fixed = ProjectExecutionCategory.objects.exclude(org_id=org_id).update(org_id=org_id)
    stats["categories"]["org_id_fixed"] += fixed

    fixed = ProjectExecutionOutcome.objects.exclude(org_id=org_id).update(org_id=org_id)
    stats["outcomes"]["org_id_fixed"] += fixed

    fixed = ProjectExecutionSubOutcome.objects.exclude(org_id=org_id).update(org_id=org_id)
    stats["sub_outcomes"]["org_id_fixed"] += fixed

    # Compute outcome weights
    outcome_weights = {}
    for r in rows:
        key = (r["checklist"], r["outcome"])
        outcome_weights[key] = outcome_weights.get(key, Decimal("0")) + r["breakup"]

    # ── Categories ────────────────────────────────────────────────────────────
    category_names = list(dict.fromkeys(r["checklist"] for r in rows))
    category_map   = {}

    for name in category_names:
        weight   = category_weights.get(name, Decimal("0"))
        existing = ProjectExecutionCategory.objects.filter(name=name).first()
        if existing:
            existing.weight_percentage = weight
            existing.save(update_fields=["weight_percentage", "updated_at"])
            stats["categories"]["updated"] += 1
            category_map[name] = existing
        else:
            obj = ProjectExecutionCategory.objects.create(
                name=name,
                org_id=org_id,
                weight_percentage=weight,
                is_deleted=False
            )
            stats["categories"]["created"] += 1
            category_map[name] = obj

    # ── Outcomes ──────────────────────────────────────────────────────────────
    outcome_keys = list(dict.fromkeys((r["checklist"], r["outcome"]) for r in rows))
    outcome_map  = {}

    for (checklist, outcome_name) in outcome_keys:
        cat_obj  = category_map[checklist]
        weight   = outcome_weights.get((checklist, outcome_name), Decimal("0"))
        existing = ProjectExecutionOutcome.objects.filter(
            category=cat_obj, name=outcome_name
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
        weight = next(
            (r["breakup"] for r in rows
             if r["checklist"] == checklist
             and r["outcome"] == outcome_name
             and r["sub_outcome"] == sub_name),
            Decimal("0")
        )
        existing = ProjectExecutionSubOutcome.objects.filter(
            outcome=outcome_obj, name=sub_name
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
        "org_id":  str(org_id),
        "message": "Project Execution master tables synced and org_id corrected successfully.",
        "stats":   stats,
    })
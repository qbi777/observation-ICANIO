# pulse_app/controller/sync_project_execution.py
"""
POST /api/v1/sync/project-execution

CSV structure (project_execution.csv):
  S. No       → marks a new Category row (e.g. "1", "2")
  Checklist   → Category name (e.g. "Initiation & Planning Phase")
  Outcome     → ProjectExecutionOutcome.name
  Sub-Outcome → ProjectExecutionSubOutcome.name (can be empty)
  Weightage   → Category-level weight% (only on category rows)
  Weightage Breakup → weight_percentage on Outcome or SubOutcome
                      THIS is the key field for score calculation

NOT seeded from CSV (reviewer fills):
  status         → None
  score          → 0
  weighted_score → 0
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


def parse_project_csv():
    """
    Parse project_execution.csv into structured category/outcome/sub-outcome rows.

    Row types:
      - Category row:    S.No is set, Outcome is empty  → new category
      - Outcome row:     Outcome is set, Sub-Outcome empty
      - Sub-Outcome row: Sub-Outcome is set
    """
    parsed = []  # list of dicts
    current_category = None
    current_outcome  = None

    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            sno         = row.get("S. No", "").strip()
            checklist   = row.get("Checklist", "").strip()
            outcome     = row.get("Outcome", "").strip()
            sub_outcome = row.get("Sub-Outcome", "").strip()
            weightage   = row.get("Weightage", "").strip()          # category-level
            wb          = row.get("Weightage Breakup", "").strip()  # outcome/sub level

            # ── Category row ──────────────────────────────────────────────────
            if sno and sno.isdigit() and checklist and not outcome:
                current_category = {
                    "name":             checklist,
                    "weight_percentage": to_decimal(weightage),
                    "type":             "category",
                }
                current_outcome = None
                parsed.append(current_category)
                continue

            # Skip footer/summary rows
            if not checklist and not outcome:
                continue

            # ── Outcome row ───────────────────────────────────────────────────
            if outcome and not sub_outcome:
                current_outcome = {
                    "type":             "outcome",
                    "category_name":    checklist or (current_category["name"] if current_category else ""),
                    "name":             outcome,
                    "weight_percentage": to_decimal(wb),  # Weightage Breakup
                }
                parsed.append(current_outcome)
                continue

            # ── Sub-Outcome row ───────────────────────────────────────────────
            if sub_outcome and current_outcome:
                parsed.append({
                    "type":             "sub_outcome",
                    "category_name":    current_outcome["category_name"],
                    "outcome_name":     current_outcome["name"],
                    "name":             sub_outcome,
                    "weight_percentage": to_decimal(wb),  # Weightage Breakup
                })

    return parsed


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def sync_project_execution(request):
    try:
        parsed = parse_project_csv()
    except FileNotFoundError:
        return Response({"success": False, "error": "project_execution.csv not found in seeds/"}, status=500)

    try:
        org_id = get_org_id()
    except ValueError as e:
        return Response({"success": False, "error": str(e)}, status=500)

    # Fix any existing rows with wrong org_id
    ProjectExecutionCategory.objects.exclude(org_id=org_id).update(org_id=org_id)
    ProjectExecutionOutcome.objects.exclude(org_id=org_id).update(org_id=org_id)
    ProjectExecutionSubOutcome.objects.exclude(org_id=org_id).update(org_id=org_id)

    stats = {
        "categories":   {"created": 0, "updated": 0},
        "outcomes":     {"created": 0, "updated": 0},
        "sub_outcomes": {"created": 0, "updated": 0},
    }

    category_map = {}
    outcome_map  = {}

    for item in parsed:

        # ── Category ──────────────────────────────────────────────────────────
        if item["type"] == "category":
            obj = ProjectExecutionCategory.objects.filter(
                org_id=org_id, name=item["name"]
            ).first()
            if obj:
                obj.weight_percentage = item["weight_percentage"]
                obj.org_id = org_id
                obj.save(update_fields=["weight_percentage", "org_id", "updated_at"])
                stats["categories"]["updated"] += 1
            else:
                obj = ProjectExecutionCategory.objects.create(
                    org_id=org_id,
                    name=item["name"],
                    weight_percentage=item["weight_percentage"],
                    is_deleted=False,
                )
                stats["categories"]["created"] += 1
            category_map[item["name"]] = obj

        # ── Outcome ───────────────────────────────────────────────────────────
        elif item["type"] == "outcome":
            cat_obj = category_map.get(item["category_name"])
            if not cat_obj:
                continue

            obj = ProjectExecutionOutcome.objects.filter(
                category=cat_obj, name=item["name"]
            ).first()
            if obj:
                # Weightage Breakup is the critical field — always update
                obj.weight_percentage = item["weight_percentage"]
                obj.org_id = org_id
                obj.save(update_fields=["weight_percentage", "org_id", "updated_at"])
                stats["outcomes"]["updated"] += 1
            else:
                obj = ProjectExecutionOutcome.objects.create(
                    org_id=org_id,
                    category=cat_obj,
                    name=item["name"],
                    weight_percentage=item["weight_percentage"],
                    is_deleted=False,
                )
                stats["outcomes"]["created"] += 1
            outcome_map[f"{item['category_name']}::{item['name']}"] = obj

        # ── Sub-Outcome ───────────────────────────────────────────────────────
        elif item["type"] == "sub_outcome":
            outcome_key = f"{item['category_name']}::{item['outcome_name']}"
            outcome_obj = outcome_map.get(outcome_key)
            if not outcome_obj:
                continue

            obj = ProjectExecutionSubOutcome.objects.filter(
                outcome=outcome_obj, name=item["name"]
            ).first()
            if obj:
                obj.weight_percentage = item["weight_percentage"]
                obj.org_id = org_id
                obj.save(update_fields=["weight_percentage", "org_id", "updated_at"])
                stats["sub_outcomes"]["updated"] += 1
            else:
                ProjectExecutionSubOutcome.objects.create(
                    org_id=org_id,
                    outcome=outcome_obj,
                    name=item["name"],
                    weight_percentage=item["weight_percentage"],
                    is_deleted=False,
                )
                stats["sub_outcomes"]["created"] += 1

    return Response({
        "success": True,
        "org_id":  str(org_id),
        "message": "Project Execution synced successfully.",
        "stats":   stats,
        "note":    "status, score, weighted_score are left empty for reviewer to fill.",
    })
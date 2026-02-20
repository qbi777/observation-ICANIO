"""
Place this file at:
  pulse_app/management/commands/seed_project_execution_csv.py

Place the CSV file at:
  pulse_app/seeds/project_execution.csv

Run manually (from the 'pulse' directory):
  python manage.py seed_project_execution_csv

Or trigger via API:
  POST /api/seed/project-execution/
"""

import csv
import os
import uuid
from decimal import Decimal, InvalidOperation

from django.core.management.base import BaseCommand
from django.db import transaction

from pulse_app.model.project_execution_models import (
    ProjectExecutionCategory,
    ProjectExecutionOutcome,
    ProjectExecutionSubOutcome,
    ProjectExecutionReview,
)
from pulse_app.model.user import User
from pulse_app.model.project import Project

# ── CONFIG ────────────────────────────────────────────────────────────────────
ORG_ID     = uuid.UUID("0d479f55-8f2a-4ac7-bb1d-54cd9d13ddfb")
USER_ID    = uuid.UUID("7aaca572-3e4e-4634-b74b-56f7b32e8b47")
PROJECT_ID = uuid.UUID("15038aa8-cd60-4e68-975c-14ac542c5050")

CSV_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "seeds",
    "project_execution.csv",
)
# ─────────────────────────────────────────────────────────────────────────────


def to_decimal(value: str, default=Decimal("0")) -> Decimal:
    """Safely convert a string like '20%', '5%', '0.25', '' → Decimal."""
    try:
        cleaned = str(value).replace("%", "").strip()
        if cleaned == "" or cleaned == "-":
            return default
        return Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return default


def compute_weighted_score(score: Decimal, weight_breakup: Decimal) -> Decimal:
    """
    weighted_score = (score / 5) * weight_breakup_percentage
    Stored as a decimal fraction (e.g., 0.75 for 75%).
    """
    try:
        if score == 0 or weight_breakup == 0:
            return Decimal("0")
        return (score / Decimal("5")) * (weight_breakup / Decimal("100"))
    except Exception:
        return Decimal("0")


def run_seed(logger=None):
    def log(msg):
        if logger:
            logger(msg)

    user    = User.objects.get(id=USER_ID)
    project = Project.objects.get(id=PROJECT_ID)

    stats = {
        "categories":   {"created": 0, "existing": 0},
        "outcomes":     {"created": 0, "existing": 0},
        "sub_outcomes": {"created": 0, "existing": 0},
        "reviews":      {"created": 0, "existing": 0},
    }

    # ── Parse CSV into structured rows ────────────────────────────────────────
    parsed_rows = []
    current_checklist = None

    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            checklist      = row.get("Checklist", "").strip()
            outcome        = row.get("Outcome", "").strip()
            sub_outcome    = row.get("Sub-Outcome", "").strip()
            status_raw     = row.get("Status", "").strip().lower()
            weightage_raw  = row.get("Weightage", "").strip()        # category-level weight
            breakup_raw    = row.get("Weightage Breakup", "").strip() # outcome/sub weight
            score_raw      = row.get("Scores (Out of 5)", "").strip()
            w_score_raw    = row.get("Weighted Score", "").strip()

            # Skip footer / summary rows
            if not checklist and not outcome:
                continue

            # Category header rows (have Checklist + Weightage, no Outcome)
            if checklist and not outcome:
                current_checklist = checklist
                # Store category-level weightage
                parsed_rows.append({
                    "type":       "category",
                    "checklist":  checklist,
                    "weightage":  to_decimal(weightage_raw),
                })
                continue

            # Inherit checklist for data rows
            if checklist:
                current_checklist = checklist

            if not current_checklist or not outcome:
                continue

            status = status_raw if status_raw in ("yes", "no") else None
            score  = to_decimal(score_raw)

            # If weighted score is provided in CSV, use it; else compute it
            w_score_csv = to_decimal(w_score_raw, default=None)
            breakup     = to_decimal(breakup_raw)
            weighted    = w_score_csv if w_score_csv is not None else compute_weighted_score(score, breakup)

            parsed_rows.append({
                "type":        "data",
                "checklist":   current_checklist,
                "outcome":     outcome,
                "sub_outcome": sub_outcome or None,
                "status":      status,
                "breakup":     breakup,
                "score":       score,
                "weighted":    weighted,
            })

    # ── Derive category weight_percentage from category header rows ───────────
    category_weights: dict[str, Decimal] = {}
    for r in parsed_rows:
        if r["type"] == "category":
            category_weights[r["checklist"]] = r["weightage"]

    # ── Derive outcome weight_percentage = sum of breakup % for that outcome ──
    # (but only for rows without a sub_outcome, because sub-outcomes share the parent breakup)
    outcome_weights: dict[tuple, Decimal] = {}  # (checklist, outcome) → weight
    for r in parsed_rows:
        if r["type"] != "data":
            continue
        key = (r["checklist"], r["outcome"])
        if key not in outcome_weights:
            outcome_weights[key] = Decimal("0")
        if r["sub_outcome"] is None:
            # Direct outcome row — its breakup IS its weight
            outcome_weights[key] += r["breakup"]
        else:
            # Sub-outcome row — add sub breakup to parent outcome weight
            outcome_weights[key] += r["breakup"]

    # ── Derive sub_outcome weight_percentage ──────────────────────────────────
    # Each sub-outcome row carries its own breakup percentage
    data_rows = [r for r in parsed_rows if r["type"] == "data"]

    with transaction.atomic():
        # ── 1. CATEGORIES ─────────────────────────────────────────────────────
        category_map: dict[str, ProjectExecutionCategory] = {}

        seen_categories = list(dict.fromkeys(
            r["checklist"] for r in data_rows
        ))

        for name in seen_categories:
            weight = category_weights.get(name, Decimal("0"))
            obj, created = ProjectExecutionCategory.objects.get_or_create(
                name=name,
                org_id=ORG_ID,
                defaults={
                    "weight_percentage": weight,
                    "created_by":        user,
                    "updated_by":        user,
                },
            )
            category_map[name] = obj
            key = "created" if created else "existing"
            stats["categories"][key] += 1
            log(f"[CATEGORY]    {'Created' if created else 'Exists'}: {name} ({weight}%)")

        # ── 2. OUTCOMES ───────────────────────────────────────────────────────
        outcome_map: dict[tuple, ProjectExecutionOutcome] = {}

        seen_outcomes = list(dict.fromkeys(
            (r["checklist"], r["outcome"]) for r in data_rows
        ))

        for (checklist, outcome_name) in seen_outcomes:
            cat_obj = category_map[checklist]
            weight  = outcome_weights.get((checklist, outcome_name), Decimal("0"))

            obj, created = ProjectExecutionOutcome.objects.get_or_create(
                category=cat_obj,
                name=outcome_name,
                defaults={
                    "org_id":           ORG_ID,
                    "weight_percentage": weight,
                    "created_by":        user,
                    "updated_by":        user,
                },
            )
            outcome_map[(checklist, outcome_name)] = obj
            key = "created" if created else "existing"
            stats["outcomes"][key] += 1
            log(f"[OUTCOME]     {'Created' if created else 'Exists'}: {checklist} → {outcome_name} ({weight}%)")

        # ── 3. SUB-OUTCOMES ───────────────────────────────────────────────────
        sub_outcome_map: dict[tuple, ProjectExecutionSubOutcome] = {}

        seen_sub = list(dict.fromkeys(
            (r["checklist"], r["outcome"], r["sub_outcome"])
            for r in data_rows
            if r["sub_outcome"]
        ))

        for (checklist, outcome_name, sub_name) in seen_sub:
            outcome_obj = outcome_map[(checklist, outcome_name)]

            # Get breakup for this specific sub_outcome row
            sub_weight = next(
                (r["breakup"] for r in data_rows
                 if r["checklist"] == checklist
                 and r["outcome"] == outcome_name
                 and r["sub_outcome"] == sub_name),
                Decimal("0")
            )

            obj, created = ProjectExecutionSubOutcome.objects.get_or_create(
                outcome=outcome_obj,
                name=sub_name,
                defaults={
                    "org_id":           ORG_ID,
                    "weight_percentage": sub_weight,
                    "created_by":        user,
                    "updated_by":        user,
                },
            )
            sub_outcome_map[(checklist, outcome_name, sub_name)] = obj
            key = "created" if created else "existing"
            stats["sub_outcomes"][key] += 1
            log(f"[SUB-OUTCOME] {'Created' if created else 'Exists'}: {outcome_name} → {sub_name} ({sub_weight}%)")

        # ── 4. REVIEWS ────────────────────────────────────────────────────────
        for r in data_rows:
            cat_obj     = category_map[r["checklist"]]
            outcome_obj = outcome_map[(r["checklist"], r["outcome"])]
            sub_obj     = sub_outcome_map.get(
                (r["checklist"], r["outcome"], r["sub_outcome"])
            ) if r["sub_outcome"] else None

            # weighted_score: recompute cleanly from score & breakup
            weighted = compute_weighted_score(r["score"], r["breakup"])

            obj, created = ProjectExecutionReview.objects.get_or_create(
                project=project,
                category=cat_obj,
                outcome=outcome_obj,
                sub_outcome=sub_obj,
                defaults={
                    "org_id":         ORG_ID,
                    "status":         r["status"],
                    "score":          r["score"],
                    "weighted_score": weighted,
                    "comments":       None,
                },
            )
            key = "created" if created else "existing"
            stats["reviews"][key] += 1
            sub_label = f" → {r['sub_outcome']}" if r["sub_outcome"] else ""
            log(
                f"[REVIEW]      {'Created' if created else 'Exists'}: "
                f"{r['checklist']} | {r['outcome']}{sub_label} "
                f"| score={r['score']} | weighted={weighted:.4f}"
            )

    return stats


class Command(BaseCommand):
    help = "Seed ProjectExecution tables from pulse_app/seeds/project_execution.csv"

    def handle(self, *args, **kwargs):
        self.stdout.write(self.style.MIGRATE_HEADING("Starting Project Execution seed..."))

        summary = run_seed(logger=lambda msg: self.stdout.write(msg))

        self.stdout.write(self.style.SUCCESS("\n✅ Seed complete!"))
        for table, counts in summary.items():
            self.stdout.write(
                f"  {table:<14}: {counts['created']} created, {counts['existing']} existing"
            )
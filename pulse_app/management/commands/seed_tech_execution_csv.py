"""
Place this file at:
  pulse_app/management/commands/seed_tech_execution_csv.py

Place the CSV file at:
  pulse_app/seeds/tech_execution.csv

Run manually:
  python manage.py seed_tech_execution_csv

Or trigger via API endpoint (wire up in urls.py):
  POST /api/seed/tech-execution/
"""

import csv
import os
import uuid
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from pulse_app.model.tech_execution_master_category import TechExecutionMasterCategory
from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric
from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview
from pulse_app.model.user import User
from pulse_app.model.project import Project

# ── CONFIG ────────────────────────────────────────────────────────────────────
ORG_ID      = uuid.UUID("0d479f55-8f2a-4ac7-bb1d-54cd9d13ddfb")
USER_ID     = uuid.UUID("7aaca572-3e4e-4634-b74b-56f7b32e8b47")
PROJECT_ID  = uuid.UUID("15038aa8-cd60-4e68-975c-14ac542c5050")
REVIEWER_ID = uuid.UUID("76f539e4-8c5e-4927-b8fb-d8e0d21bc024")

CSV_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "seeds",
    "tech_execution.csv",
)
# ─────────────────────────────────────────────────────────────────────────────


def parse_percentage(value: str) -> Decimal:
    """Convert '10%' or '0%' → Decimal(10) / Decimal(0)."""
    try:
        return Decimal(str(value).replace("%", "").strip())
    except Exception:
        return Decimal("0")


def run_seed(logger=None):
    """
    Core seed logic – called both from the management command and the API view.
    Returns a dict with summary info.
    """
    def log(msg):
        if logger:
            logger(msg)

    user    = User.objects.get(id=USER_ID)
    project = Project.objects.get(id=PROJECT_ID)
    reviewer = User.objects.get(id=REVIEWER_ID)

    categories_created  = 0
    categories_existing = 0
    metrics_created     = 0
    metrics_existing    = 0
    reviews_created     = 0
    reviews_existing    = 0

    # Keep a running category name so blank rows inherit from the last filled row
    current_category_name = None

    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)

        rows = []
        for row in reader:
            cat = row.get("Category", "").strip()
            sub = row.get("Sub Category", "").strip()
            weight_raw    = row.get("Weight (%)", "0").strip()
            criteria_raw  = row.get("Scoring Criteria (0-5)", "0").strip()
            score_raw     = row.get("Score", "0").strip()
            comments      = row.get("Comments", "").strip()

            # Skip summary / footer rows (no sub-category)
            if not sub:
                continue

            # Inherit category if blank
            if cat:
                current_category_name = cat
            if not current_category_name:
                continue

            rows.append({
                "category":  current_category_name,
                "sub":       sub,
                "weight":    parse_percentage(weight_raw),
                "criteria":  int(criteria_raw) if criteria_raw.isdigit() else 0,
                "score":     parse_percentage(score_raw),
                "comments":  comments,
            })

    with transaction.atomic():
        # ── 1. MASTER CATEGORIES ────────────────────────────────────────────
        category_names = list(dict.fromkeys(r["category"] for r in rows))  # preserve order, deduplicate

        category_map: dict[str, TechExecutionMasterCategory] = {}

        for name in category_names:
            obj, created = TechExecutionMasterCategory.objects.get_or_create(
                name=name,
                defaults={
                    "org_id":     ORG_ID,
                    "created_by": user,
                    "updated_by": user,
                },
            )
            category_map[name] = obj
            if created:
                categories_created += 1
                log(f"[CATEGORY] Created: {name}")
            else:
                categories_existing += 1
                log(f"[CATEGORY] Already exists: {name}")

        # ── 2. MASTER METRICS ───────────────────────────────────────────────
        metric_map: dict[tuple, TechExecutionMasterMetric] = {}

        for r in rows:
            category_obj = category_map[r["category"]]

            obj, created = TechExecutionMasterMetric.objects.get_or_create(
                category=category_obj,
                sub_category=r["sub"],
                defaults={
                    "org_id":           ORG_ID,
                    "metric_percentage": r["weight"],
                    "weight_percentage": 0,         # weight_percentage is 0-3 scale; CSV only has % so default 0
                    "scoring_criteria":  r["criteria"],
                    "created_by":        user,
                    "updated_by":        user,
                },
            )
            metric_map[(r["category"], r["sub"])] = obj
            if created:
                metrics_created += 1
                log(f"[METRIC]   Created: {r['category']} → {r['sub'][:60]}")
            else:
                metrics_existing += 1
                log(f"[METRIC]   Already exists: {r['category']} → {r['sub'][:60]}")

        # ── 3. PROJECT REVIEWS ──────────────────────────────────────────────
        for r in rows:
            metric_obj = metric_map[(r["category"], r["sub"])]

            # score_percentage = score (raw % from CSV)
            obj, created = TechExecutionProjectReview.objects.get_or_create(
                project=project,
                master_metric=metric_obj,
                defaults={
                    "org_id":           ORG_ID,
                    "score":            r["score"],
                    "score_percentage": r["score"],
                    "comments":         r["comments"] or None,
                    "reviewer":         reviewer,
                    "created_by":       user,
                    "updated_by":       user,
                },
            )
            if created:
                reviews_created += 1
                log(f"[REVIEW]   Created: project={PROJECT_ID} | metric={metric_obj.id}")
            else:
                reviews_existing += 1
                log(f"[REVIEW]   Already exists: project={PROJECT_ID} | metric={metric_obj.id}")

    return {
        "categories": {"created": categories_created, "existing": categories_existing},
        "metrics":    {"created": metrics_created,    "existing": metrics_existing},
        "reviews":    {"created": reviews_created,    "existing": reviews_existing},
    }


class Command(BaseCommand):
    help = "Seed TechExecution tables from the CSV file in pulse_app/seeds/"

    def handle(self, *args, **kwargs):
        self.stdout.write(self.style.MIGRATE_HEADING("Starting Tech Execution seed..."))

        summary = run_seed(logger=lambda msg: self.stdout.write(msg))

        self.stdout.write(self.style.SUCCESS("\n✅ Seed complete!"))
        self.stdout.write(
            f"  Categories : {summary['categories']['created']} created, {summary['categories']['existing']} existing\n"
            f"  Metrics    : {summary['metrics']['created']} created, {summary['metrics']['existing']} existing\n"
            f"  Reviews    : {summary['reviews']['created']} created, {summary['reviews']['existing']} existing"
        )
"""
Place this file at:
  pulse_app/management/commands/seed_devops_execution_csv.py

Place the CSV file at:
  pulse_app/seeds/devops_execution.csv

Run manually (from the 'pulse' directory):
  python manage.py seed_devops_execution_csv

Or trigger via API:
  POST /api/seed/devops-execution/
"""

import csv
import os
import uuid

from django.core.management.base import BaseCommand
from django.db import transaction

# Adjust these imports to match your actual model file/module path
from pulse_app.model.devops_models import Checklist, DevOpsReview
from pulse_app.model.user import User
from pulse_app.model.project import Project

# ── CONFIG ────────────────────────────────────────────────────────────────────
ORG_ID     = uuid.UUID("0d479f55-8f2a-4ac7-bb1d-54cd9d13ddfb")
USER_ID    = uuid.UUID("7aaca572-3e4e-4634-b74b-56f7b32e8b47")
PROJECT_ID = uuid.UUID("15038aa8-cd60-4e68-975c-14ac542c5050")

CSV_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "seeds",
    "devops_execution.csv",
)
# ─────────────────────────────────────────────────────────────────────────────


def to_float(value: str, default: float = 0.0) -> float:
    """Safely convert a string to float."""
    try:
        cleaned = str(value).strip()
        if cleaned in ("", "-", "N/A"):
            return default
        return float(cleaned)
    except (ValueError, TypeError):
        return default


def run_seed(logger=None):
    def log(msg):
        if logger:
            logger(msg)

    user    = User.objects.get(id=USER_ID)
    project = Project.objects.get(id=PROJECT_ID)

    stats = {
        "checklists": {"created": 0, "existing": 0},
        "reviews":    {"created": 0, "existing": 0},
    }

    # ── Parse CSV ─────────────────────────────────────────────────────────────
    parsed_rows = []
    current_checklist_name = None
    current_scores         = 10.0  # default score range if not provided

    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            checklist_name = row.get("Checklist", "").strip()
            audit_item     = row.get("Audit Item", "").strip()
            scores_raw     = row.get("Scores", "").strip()
            status_raw     = row.get("Status (Yes/No)", "").strip()
            actual_raw     = row.get("Actual Score", "").strip()
            comments       = row.get("Comments", "").strip()

            # Skip footer / total row
            if not audit_item or audit_item.lower() in ("total score", ""):
                continue

            # Inherit checklist name
            if checklist_name:
                current_checklist_name = checklist_name

            # Inherit scores (only the first row of each checklist group has it)
            if scores_raw and scores_raw not in ("", "-"):
                current_scores = to_float(scores_raw, default=10.0)

            if not current_checklist_name:
                continue

            # Normalise status
            status = None
            if status_raw.lower() == "yes":
                status = "Yes"
            elif status_raw.lower() == "no":
                status = "No"

            # actual_score: 0 if No, use CSV value if Yes
            if status == "No":
                actual_score = 0.0
            else:
                actual_score = to_float(actual_raw, default=0.0)

            # Clean up comments
            clean_comment = comments if comments and comments not in ("-", "N/A") else None

            parsed_rows.append({
                "checklist":    current_checklist_name,
                "scores":       current_scores,
                "audit_item":   audit_item,
                "status":       status,
                "actual_score": actual_score,
                "comments":     clean_comment,
            })

    with transaction.atomic():
        # ── 1. CHECKLISTS ─────────────────────────────────────────────────────
        # Deduplicate while preserving order
        seen = {}
        for r in parsed_rows:
            name = r["checklist"]
            if name not in seen:
                seen[name] = r["scores"]

        checklist_map: dict[str, Checklist] = {}

        for name, scores in seen.items():
            obj, created = Checklist.objects.get_or_create(
                checklist=name,
                org_id=ORG_ID,
                defaults={
                    "scores":     scores,
                    "created_by": user,
                    "updated_by": user,
                },
            )
            checklist_map[name] = obj
            key = "created" if created else "existing"
            stats["checklists"][key] += 1
            log(f"[CHECKLIST] {'Created' if created else 'Exists'}: {name} (scores={scores})")

        # ── 2. DEVOPS REVIEWS ─────────────────────────────────────────────────
        for r in parsed_rows:
            checklist_obj = checklist_map[r["checklist"]]

            obj, created = DevOpsReview.objects.get_or_create(
                project=project,
                checklist=checklist_obj,
                audit_item=r["audit_item"],
                defaults={
                    "org_id":       ORG_ID,
                    "status":       r["status"],
                    "actual_score": r["actual_score"],
                    "comment":      r["comments"],
                    "created_by":   user,
                    "updated_by":   user,
                },
            )
            key = "created" if created else "existing"
            stats["reviews"][key] += 1
            log(
                f"[REVIEW]    {'Created' if created else 'Exists'}: "
                f"{r['checklist']} | {r['audit_item'][:60]} "
                f"| status={r['status']} | actual_score={r['actual_score']}"
            )

    return stats


class Command(BaseCommand):
    help = "Seed DevOps Checklist & Review tables from pulse_app/seeds/devops_execution.csv"

    def handle(self, *args, **kwargs):
        self.stdout.write(self.style.MIGRATE_HEADING("Starting DevOps Execution seed..."))

        summary = run_seed(logger=lambda msg: self.stdout.write(msg))

        self.stdout.write(self.style.SUCCESS("\n✅ Seed complete!"))
        for table, counts in summary.items():
            self.stdout.write(
                f"  {table:<12}: {counts['created']} created, {counts['existing']} existing"
            )
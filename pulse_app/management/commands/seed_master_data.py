import csv
import os
from django.core.management.base import BaseCommand
from django.conf import settings

from pulse_app.models import (
    Role,
    Designation,
    InternDesignationRole,
    ProjectType,
    ProjectStatus,
    Region,
)


class Command(BaseCommand):
    help = "Seed master data from CSV files"

    def handle(self, *args, **kwargs):
        base_path = os.path.join(settings.BASE_DIR, "pulse_app", "seeds")

        self.seed_roles(os.path.join(base_path, "roles.csv"))
        self.seed_designations(os.path.join(base_path, "designation_roles.csv"))
        self.seed_intern_designations(os.path.join(base_path, "intern_designation_roles.csv"))
        self.seed_project_types(os.path.join(base_path, "project_types.csv"))
        self.seed_project_status(os.path.join(base_path, "project_status.csv"))
        self.seed_regions(os.path.join(base_path, "regions.csv"))

        self.stdout.write(self.style.SUCCESS("✅ Master data seeded successfully"))

    # ---------- Roles ----------
    def seed_roles(self, path):
        self._seed_simple_name(Role, path, "role")

    # ---------- Designations ----------
    def seed_designations(self, path):
        self._seed_simple_name(Designation, path, "designation_roles")

    def seed_intern_designations(self, path):
        self._seed_simple_name(InternDesignationRole, path, "designation_roles")

    # ---------- Projects ----------
    def seed_project_types(self, path):
        self._seed_simple_name(ProjectType, path, "project_type")

    def seed_project_status(self, path):
        self._seed_simple_name(ProjectStatus, path, "status")

    # ---------- Regions ----------
    def seed_regions(self, path):
        self._seed_simple_name(Region, path, "name")

    # ---------- Generic Helper ----------
    def _seed_simple_name(self, model, path, column_name):
        if not os.path.exists(path):
            self.stdout.write(self.style.WARNING(f"⚠️ File not found: {path}"))
            return

        with open(path, newline="", encoding="utf-8") as file:
            reader = csv.DictReader(file)

            for row in reader:
                value = row.get(column_name, "").strip()
                if not value:
                    continue

                model.objects.get_or_create(name=value)

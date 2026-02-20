import csv
from django.core.management.base import BaseCommand
from pulse_app.model import University

class Command(BaseCommand):
    help = "Load universities from CSV"

    def handle(self, *args, **kwargs):
        file_path = "pulse_app/seeds/universities.csv"

        with open(file_path, newline='', encoding='utf-8') as file:
            reader = csv.DictReader(file)

            for row in reader:
                University.objects.get_or_create(
                    name=row["name"]
                )

        self.stdout.write(self.style.SUCCESS("Universities loaded successfully"))

import csv
from django.core.management.base import BaseCommand
from pulse_app.model import Degree

class Command(BaseCommand):
    help = "Load degrees from CSV"

    def handle(self, *args, **kwargs):
        file_path = "pulse_app/seeds/degrees.csv"

        with open(file_path, newline='', encoding='utf-8') as file:
            reader = csv.DictReader(file)

            for row in reader:
                Degree.objects.get_or_create(
                    name=row["name"]
                )

        self.stdout.write(self.style.SUCCESS("Degrees loaded successfully"))

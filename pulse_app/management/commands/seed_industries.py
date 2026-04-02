from django.core.management.base import BaseCommand
import csv
from pulse_app.model.industry import Industry

class Command(BaseCommand):
    help = "Import industries from CSV"

    def handle(self, *args, **kwargs):
        with open('industries.csv', newline='', encoding='utf-8') as file:
            reader = csv.DictReader(file)

            for row in reader:
                name = row.get("name")
                if name:
                    Industry.objects.get_or_create(name=name)

        self.stdout.write(self.style.SUCCESS("Data imported successfully ✅"))
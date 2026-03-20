# pulse/celery.py
"""
Celery application configuration for Pulse.

This module is imported by pulse/__init__.py so the Celery app is
available as soon as Django starts — required for @shared_task to
auto-discover tasks across all installed apps.

Worker start command:
    celery -A pulse worker --loglevel=info

Beat scheduler (optional — for periodic tasks):
    celery -A pulse beat --loglevel=info
"""
import os

from celery import Celery

# Tell Celery which Django settings module to use
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "pulse.settings")

app = Celery("pulse")

# Read all CELERY_* settings from Django settings.py
app.config_from_object("django.conf:settings", namespace="CELERY")

# Auto-discover tasks.py in every installed Django app
app.autodiscover_tasks()


@app.task(bind=True, ignore_result=True)
def debug_task(self):
    """Utility task — prints request info. Use to verify worker is running."""
    print(f"Request: {self.request!r}")
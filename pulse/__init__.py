# pulse/__init__.py
"""
Importing the Celery application here ensures it is initialised when Django
starts. This is required so that the @shared_task decorator used in
pulse_app/tasks.py can bind to the correct Celery app instance.

Without this import, tasks defined with @shared_task will not be
discoverable by the worker process.

Reference: https://docs.celeryq.dev/en/stable/django/first-steps-with-django.html
"""
from .celery import app as celery_app  # noqa: F401

__all__ = ("celery_app",)
# pulse_app/utils/message_loader.py
#
# DEPRECATED — All message files are loaded centrally in pulse_app/apps.py ready()
# and stored in settings.ALL_MESSAGES, settings.ERROR_MESSAGES, settings.SUCCESS_MESSAGES.
#
# Use:
#   from django.conf import settings
#   msg = settings.SUCCESS_MESSAGES.get("CODE") or settings.ERROR_MESSAGES.get("CODE")
#
# This file is kept for backward compatibility. Do NOT add new imports from here.

from django.conf import settings

# Backward-compatible aliases — read from already-loaded settings, no file I/O.
PROJECT_MESSAGES = getattr(settings, "ALL_MESSAGES", {})
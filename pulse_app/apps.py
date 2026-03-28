# pulse_app/apps.py
import logging
import os
import json
from django.apps import AppConfig
from django.conf import settings

logger = logging.getLogger(__name__)


class PulseAppConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "pulse_app"

    def ready(self):
        """Load all message JSON files and import signals."""
        # Import signals
        import pulse_app.signals  # noqa: F401

        # Load messages
        message_dir = os.path.join(os.path.dirname(__file__), "message")
        all_messages = {}

        json_files = [
            "auth_messages.json",
            "validation_messages.json",
            "user_messages.json",
            "project_messages.json",
            "client_messages.json",
            "organisation_messages.json",

            "resource_allocation_messages.json", 
            "rr_messages.json",
            "document_messages.json"

            "resource_allocation_messages.json",
            "rr_messages.json",

            "asset_messages.json",

        ]

        for json_file in json_files:
            file_path = os.path.join(message_dir, json_file)
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    loaded_data = json.load(f)
                    for k, v in loaded_data.items():
                        if isinstance(v, dict):
                            all_messages[k] = v
                logger.info("Loaded message file: %s", json_file)
            except FileNotFoundError:
                logger.warning("Message file not found: %s at %s", json_file, file_path)
            except json.JSONDecodeError as e:
                logger.error("Invalid JSON in message file %s: %s", json_file, e)

        # Store all messages in settings
        settings.ALL_MESSAGES = all_messages
        settings.ERROR_MESSAGES = {
            code: msg for code, msg in all_messages.items()
            if msg.get("type") in ["ERROR", "WARNING"]
        }
        settings.SUCCESS_MESSAGES = {
            code: msg for code, msg in all_messages.items()
            if msg.get("type") in ["SUCCESS", "INFO"]
        }

        logger.info(
            "Messages loaded — total: %d, errors: %d, success: %d",
            len(all_messages),
            len(settings.ERROR_MESSAGES),
            len(settings.SUCCESS_MESSAGES)
        )

# pulse_app/apps.py
import os
import json
from django.apps import AppConfig
from django.conf import settings


class PulseAppConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "pulse_app"

    def ready(self):
        """Load all message JSON files and import signals"""
        # Import signals
        import pulse_app.signals

        # Load messages
        message_dir = os.path.join(os.path.dirname(__file__), "message")
        all_messages = {}

        # Load all message JSON files into one place (single source for common response handler)
        json_files = [
            "auth_messages.json",
            "validation_messages.json",
            "user_messages.json",
            "project_messages.json",
            "tech_weightage_messages.json",
            "client_messages.json",
        ]
        for json_file in json_files:
            file_path = os.path.join(message_dir, json_file)
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    loaded_data = json.load(f)
                    # Only merge dict entries (some files have string values)
                    for k, v in loaded_data.items():
                        if isinstance(v, dict):
                            all_messages[k] = v
                    print(f"✓ Loaded {json_file}")
            except FileNotFoundError:
                print(f" WARNING: {json_file} not found at {file_path}")
            except json.JSONDecodeError as e:
                print(f" ERROR: Invalid JSON in {json_file}: {e}")

        # Store all messages
        settings.ALL_MESSAGES = all_messages

        # Separate by type for easy access
        settings.ERROR_MESSAGES = {
            code: msg for code, msg in all_messages.items()
            if msg.get("type") in ["ERROR", "WARNING"]
        }

        settings.SUCCESS_MESSAGES = {
            code: msg for code, msg in all_messages.items()
            if msg.get("type") in ["SUCCESS", "INFO"]
        }

        print(f"✓ Loaded {len(all_messages)} total messages")
        print(f"  - {len(settings.ERROR_MESSAGES)} error/warning messages")
        print(f"  - {len(settings.SUCCESS_MESSAGES)} success/info messages")
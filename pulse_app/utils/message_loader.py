import os
import json
from django.conf import settings

MESSAGES_PATH = os.path.join(
    settings.BASE_DIR,
    'pulse_app',
    'message',
    'project_messages.json'
)

try:
    with open(MESSAGES_PATH, 'r') as f:
        PROJECT_MESSAGES = json.load(f)
except Exception as e:
    print("Error loading message file:", e)
    PROJECT_MESSAGES = {}
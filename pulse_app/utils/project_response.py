import json
import os
from django.conf import settings
from rest_framework.response import Response
from rest_framework import status

MESSAGES_PATH = os.path.join(
    settings.BASE_DIR,
    'pulse_app',
    'message',
    'project_messages.json'
)

try:
    with open(MESSAGES_PATH, 'r') as f:
        PROJECT_MESSAGES = json.load(f)
except Exception:
    PROJECT_MESSAGES = {}

def get_message(code):
    print("Fetching message for code:", code)
    return PROJECT_MESSAGES.get(code, {
        "httpStatus": 500,
        "type": "ERROR",
        "message": "Internal Server Error",
        "description": "Unexpected error occurred"
    })

def build_project_response(code, data=None, errors=None):
    msg = get_message(code)
    print("Building response with message:", msg)
    return Response(
        {
            "success": msg["type"] == "SUCCESS",
            "code": code,
            "message": msg["message"],
            "description": msg.get("description"),
            "data": data,
            "errors": errors
        },
        status=msg.get("httpStatus", status.HTTP_500_INTERNAL_SERVER_ERROR)
    )

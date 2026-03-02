"""
Delegate to common exception_handler for consistent response format and logging.
All project/tech/devops codes are loaded in apps.py (project_messages.json etc.) into ERROR_MESSAGES/SUCCESS_MESSAGES.
"""
from pulse_app.utils.exception_handler import api_response


def build_project_response(code, data=None, errors=None):
    """Use common api_response so logging and format are handled in exception_handler."""
    return api_response(code, data=data, errors=errors)

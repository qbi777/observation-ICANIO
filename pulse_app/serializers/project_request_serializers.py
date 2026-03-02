"""
Request serializers for project endpoints (validation only, no business logic).
"""
from rest_framework import serializers


class ListProjectsHubRequestSerializer(serializers.Serializer):
    """Validate POST body for get_projects_hub (page, page_size, filter)."""
    page = serializers.IntegerField(default=1, min_value=1, required=False)
    page_size = serializers.IntegerField(default=10, min_value=1, max_value=100, required=False)
    filter = serializers.DictField(required=False, default=dict)

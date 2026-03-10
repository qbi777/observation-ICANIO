"""
Request serializers for project endpoints (validation only, no business logic).
"""
from rest_framework import serializers


class ListProjectsHubRequestSerializer(serializers.Serializer):

    page = serializers.IntegerField(default=1, min_value=1, required=False)
    page_size = serializers.IntegerField(default=10, min_value=1, max_value=100, required=False)

    sort_by = serializers.CharField(required=False)
    sort_order = serializers.ChoiceField(
        choices=["asc", "desc"],
        required=False,
        default="desc"
    )

    filter = serializers.DictField(required=False, default=dict)
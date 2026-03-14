"""
Request serializers for project endpoints (validation only, no business logic).
"""
from rest_framework import serializers

class SortField(serializers.Serializer):
    field = serializers.ChoiceField(choices=[
        "project_name",
        "client_name",
        "technical",
        "execution",
        "devops",
        "consolidated",
        "status_name",
        "created_at",
    ])
    order = serializers.ChoiceField(choices=["asc", "desc"], default="asc")


class ListProjectsHubRequestSerializer(serializers.Serializer):
    page      = serializers.IntegerField(default=1,  min_value=1,            required=False)
    page_size = serializers.IntegerField(default=10, min_value=1, max_value=100, required=False)

    # sort_by is now a LIST of {field, order} objects — nullable
    sort_by = serializers.ListField(
        child=SortField(),
        required=False,
        allow_null=True,
        default=None,
    )

    filter = serializers.DictField(required=False, default=dict)
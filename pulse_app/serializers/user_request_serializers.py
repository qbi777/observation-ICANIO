"""Request serializers for user endpoints (validation only)."""
from rest_framework import serializers


class ListUsersRequestSerializer(serializers.Serializer):
    """Validate POST body for list_users."""
    filter = serializers.DictField(required=False, default=dict)
    page_size = serializers.IntegerField(default=10, min_value=1, max_value=100)
    page_number = serializers.IntegerField(default=1, min_value=1)

    def get_filter_params(self):
        f = self.validated_data.get("filter") or {}
        return {
            "search": f.get("search", ""),
            "designation_id": f.get("designation_id", ""),
            "experience": f.get("experience"),
        }


class SeedRequestSerializer(serializers.Serializer):
    """Validate optional body for seed endpoints."""
    organization_id = serializers.UUIDField(required=False, allow_null=True)

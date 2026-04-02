"""
Request serializers for client endpoints (validation only, no business logic).
"""
from rest_framework import serializers


class ListClientsRequestSerializer(serializers.Serializer):
    """Validate POST body for list_clients."""
    filter = serializers.DictField(required=False, default=dict)
    page_size = serializers.IntegerField(default=10, min_value=1, max_value=100)
    page_number = serializers.IntegerField(default=1, min_value=1)
    sort_by = serializers.CharField(required=False, default="created_at")
    sort_order = serializers.ChoiceField(
        choices=["asc", "desc"],
        required=False,
        default="desc"
    )

    def get_filter_params(self):
        f = self.validated_data.get("filter") or {}
        return {
            "search": f.get("search", ""),
            "client_id": f.get("client_id", ""),
            "region_id": f.get("region_id", ""),
            "managed_id": f.get("managed_id", ""),
            "industry_id": f.get("industry_id", ""),
            "sort_by": f.get("sort_by") or self.validated_data.get("sort_by", "created_at"),
            "sort_order": f.get("sort_order") or self.validated_data.get("sort_order", "desc"),
        }


class DeleteClientRequestSerializer(serializers.Serializer):
    """Validate request body for delete_client (user_id required)."""
    user_id = serializers.UUIDField(required=True)


class UpdateClientRequestSerializer(serializers.Serializer):
    """Validate PUT body for update_client (only allowed fields)."""
    name = serializers.CharField(required=False, allow_blank=True)
    contact_email = serializers.EmailField(required=False, allow_blank=True)
    contact_person = serializers.CharField(required=False, allow_blank=True)
    phone = serializers.CharField(required=False, allow_blank=True)
    locality = serializers.CharField(required=False, allow_blank=True)
    industry = serializers.UUIDField(required=False, allow_null=True)
    region = serializers.UUIDField(required=False)
    managed_by = serializers.UUIDField(required=False)

"""Request serializers for user endpoints (validation only)."""
from rest_framework import serializers


from rest_framework import serializers
 
class ListUsersRequestSerializer(serializers.Serializer):
    """Validate POST body for list_users."""
    filter      = serializers.DictField(required=False, default=dict)
    page_size   = serializers.IntegerField(default=10, min_value=1, max_value=100)
    page_number = serializers.IntegerField(default=1, min_value=1)
    sort_by     = serializers.CharField(required=False, default="created_at")
    sort_order  = serializers.ChoiceField(choices=["asc", "desc"], required=False, default="desc")
 
    def get_filter_params(self):
        f = self.validated_data.get("filter") or {}
 
        # Convert total_experience safely — None / null / "" all become None
        raw_exp    = f.get("total_experience")
        experience = None
        if raw_exp not in (None, "", "null"):
            try:
                experience = float(raw_exp)
            except (TypeError, ValueError):
                experience = None
 
        return {
            "search":         f.get("search", ""),
            "designation_id": f.get("designation_id", ""),
            "experience":     experience,           # service reads "experience"
            "sort_by":        f.get("sort_by")    or self.validated_data.get("sort_by",    "created_at"),
            "sort_order":     f.get("sort_order") or self.validated_data.get("sort_order", "desc"),
        }
 
 
class SeedRequestSerializer(serializers.Serializer):
    """Validate optional body for seed endpoints."""
    organization_id = serializers.UUIDField(required=False, allow_null=True)
from rest_framework import serializers
from pulse_app.model.client import Client


class ClientListSerializer(serializers.ModelSerializer):
    managed_by = serializers.SerializerMethodField()
    region = serializers.SerializerMethodField()
    project_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Client
        fields = [
            "id",
            "name",
            "industry",        # ✅ added
            "contact_email",   # ✅ added
            "contact_person",  # ✅ added
            "phone",           # ✅ added
            "locality",        # ✅ added
            "managed_by",
            "region",
            "project_count",
            "created_at",      # ✅ added
            "updated_at",      # ✅ added
        ]

    def get_managed_by(self, obj):
        if obj.managed_by:
            return f"{obj.managed_by.first_name} {obj.managed_by.last_name}"
        return None

    def get_region(self, obj):
        if obj.region:
            return obj.region.name
        return None
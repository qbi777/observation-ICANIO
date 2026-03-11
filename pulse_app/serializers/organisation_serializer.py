from rest_framework import serializers
from pulse_app.model.organisation import Organisation


class OrganisationSerializer(serializers.ModelSerializer):

    region = serializers.SerializerMethodField()

    class Meta:
        model = Organisation
        fields = [
            "id",
            "name",
            "contact_email",
            "locality",
            "region",
            "is_active",
            "created_at",
            "updated_at",
        ]

    def get_region(self, obj):
        if obj.region:
            return {
                "id": str(obj.region.id),
                "name": obj.region.name,
            }
        return None
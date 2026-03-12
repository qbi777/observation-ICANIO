# pulse_app/serializers/organisation_serializer.py

from rest_framework import serializers
from pulse_app.model.organisation import Organisation


# ─────────────────────────────────────────────────────────────────────────────
# READ — used by service layer to serialise ORM instances to dicts
# ─────────────────────────────────────────────────────────────────────────────

class OrganisationSerializer(serializers.ModelSerializer):
    """
    Read-only serialiser.
    Used in: get_organisation_service, update_organisation_service,
             create_organisation_service, list_organisations_service.
    """

    region = serializers.SerializerMethodField()

    class Meta:
        model  = Organisation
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
            return {"id": str(obj.region.id), "name": obj.region.name}
        return None


# ─────────────────────────────────────────────────────────────────────────────
# CREATE — validates POST /organisations body
# ─────────────────────────────────────────────────────────────────────────────

class OrganisationCreateSerializer(serializers.Serializer):
    """
    All four fields are validated here; deeper business rules
    (uniqueness, region existence) are enforced in the service layer.

    Required:  name, contact_email, locality
    Optional:  region (UUID), is_active (default True)
    """

    name          = serializers.CharField(max_length=200)
    contact_email = serializers.EmailField()
    locality      = serializers.CharField(max_length=200)
    region        = serializers.UUIDField(required=False, allow_null=True)
    is_active     = serializers.BooleanField(required=False, default=True)


# ─────────────────────────────────────────────────────────────────────────────
# UPDATE — validates PUT /org/<org_id> body
# ─────────────────────────────────────────────────────────────────────────────

class OrganisationUpdateSerializer(serializers.Serializer):
    """
    All fields are optional — send only what you want to change.
    Passing region: null explicitly clears the region FK.
    """

    name          = serializers.CharField(max_length=200, required=False)
    contact_email = serializers.EmailField(               required=False)
    locality      = serializers.CharField(max_length=200, required=False)
    region        = serializers.UUIDField(required=False, allow_null=True)
    is_active     = serializers.BooleanField(required=False)
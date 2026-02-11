from rest_framework import serializers
from pulse_app.model.client import Client
from pulse_app.model.organisation import Organisation


class ClientCreateSerializer(serializers.ModelSerializer):

    class Meta:
        model = Client
        fields = [
            'id',
            'name',
            'contact_email',
            'contact_person',
            'phone',
            'locality',
            'region_id',
            'managed_by',
            'organization_id',
            'is_active',
            'created_at'
        ]

        read_only_fields = [
            'id',
            'organization_id',
            'is_active',
            'created_at'
        ]

    def create(self, validated_data):
        request = self.context.get('request')
        user = request.user if request else None

        # 🔹 Assign organization & created_by
        if user and user.is_authenticated:
            validated_data['organization'] = user.organization
            validated_data['created_by'] = user
        else:
            # For non-auth testing
            org = Organisation.objects.first()
            if not org:
                raise serializers.ValidationError(
                    {"organization": "Organization not found. Please create one."}
                )
            validated_data['organization'] = org
            validated_data['created_by'] = None

        # 🔹 System-controlled fields
        validated_data['is_active'] = True
        validated_data['is_deleted'] = False

        return super().create(validated_data)

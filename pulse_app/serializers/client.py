from rest_framework import serializers
from pulse_app.model.client import Client
from pulse_app.model.organisation import Organisation
from pulse_app.model.project import Project
from pulse_app.model.region import Region
from pulse_app.model.user import User
from pulse_app.constants.validation_codes import ValidationCodes
from pulse_app.utils.exception_handler import AppException
import uuid

class  ClientCreateSerializer(serializers.ModelSerializer):
    region = serializers.UUIDField(write_only=True)
    managed_by = serializers.UUIDField(write_only=True)
    user_id = serializers.UUIDField(write_only=True, required=True)
    
    class Meta:
        model = Client
        fields = [
            'id',
            'name',
            'contact_email',
            'contact_person',
            'phone',
            'locality',
            'region',
            'user_id',           
            'managed_by',
            'is_active',
            'created_at'
        ]
        read_only_fields = ['id', 'is_active', 'created_at']

    def validate_name(self, value):
        """Block duplicate client name per org."""
        if not value:
            return value
        organisation_id = self.context.get("request").user.organization_id
        if Client.objects.filter(
                name=value.strip(),
                organization_id=organisation_id,
                is_deleted=False
        ).exists():
            raise serializers.ValidationError("Client with this name already exists.")
        return value

    def validate_contact_email(self, value):
        """Block duplicate client email per org."""
        if not value:
            return value
        organisation_id = self.context.get("request").user.organization_id
        if Client.objects.filter(
                contact_email__iexact=value.strip(),
                organization_id=organisation_id,
                is_deleted=False
        ).exists():
            raise serializers.ValidationError("Client with this email already exists.")
        return value

    def validate_phone(self, value):
        """Block duplicate phone per org."""
        if not value:
            return value
        organisation_id = self.context.get("request").user.organization_id
        if Client.objects.filter(
                phone=value.strip(),
                organization_id=organisation_id,
                is_deleted=False
        ).exists():
            raise serializers.ValidationError("Client with this phone number already exists.")
        return value

    def validate(self, attrs):
        return attrs

    def create(self, validated_data):
        # --- handle foreign keys ---
        region_id = validated_data.pop('region', None)
        managed_by_id = validated_data.pop('managed_by', None)
        user_id = validated_data.pop('user_id', None)   # created_by

        if region_id:
            try:
                region = Region.objects.get(id=region_id)
                validated_data['region'] = region
            except Region.DoesNotExist:
                raise serializers.ValidationError({"region": "Region not found"})

        if managed_by_id:
            try:
                user = User.objects.get(id=managed_by_id)
                validated_data['managed_by'] = user
            except User.DoesNotExist:
                raise serializers.ValidationError({"managed_by": "User not found"})

        if user_id:
            try:
                creator = User.objects.get(id=user_id)
                validated_data['created_by'] = creator   # <-- store in created_by_id
            except User.DoesNotExist:
                raise serializers.ValidationError({"user_id": "User not found"})

        # --- set defaults ---
        validated_data['is_active'] = True
        validated_data['is_deleted'] = False
        validated_data['organization'] = Organisation.objects.first()

        return super().create(validated_data)
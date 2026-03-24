from rest_framework import serializers
from pulse_app.model.client import Client
from pulse_app.model.organisation import Organisation
from pulse_app.model.project import Project
from pulse_app.model.region import Region
from pulse_app.model.industry import Industry
from pulse_app.model.user import User
from pulse_app.constants.validation_codes import ValidationCodes
from pulse_app.utils.exception_handler import AppException
from pulse_app.service.client_service import _normalize_name


class  ClientCreateSerializer(serializers.ModelSerializer):
    region = serializers.UUIDField(write_only=True)
    industry_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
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
            'industry_id',
            'region',
            'user_id',           
            'managed_by',
            'is_active',
            'created_at'
        ]
        read_only_fields = ['id', 'is_active', 'created_at']

    def validate_name(self, value):
        if not value:
           return value
        organisation_id = self.context.get("request").user.organization_id
        normalized_input = _normalize_name(value)
        duplicate = False

        if Client.objects.filter(
           name__iexact=value.strip(),
           organization_id=organisation_id,
           is_deleted=False
    ).exists():
         duplicate = True

        if not duplicate:
           for client in Client.objects.filter(
               organization_id=organisation_id,
               is_deleted=False
        ):
            if _normalize_name(client.name) == normalized_input:
                duplicate = True
                break

        if duplicate:
            raise serializers.ValidationError("Client with this name already exists.")
        return value

    def validate_contact_email(self, value):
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
        user_id = validated_data.pop('user_id', None) 
        industry_id = validated_data.pop('industry_id', None)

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
            
        if industry_id := validated_data.pop('industry', None):
            try:
                industry = Industry.objects.get(id=industry_id)
                validated_data['industry'] = industry
            except Industry.DoesNotExist:
                raise serializers.ValidationError({"industry_id": "Industry not found"})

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
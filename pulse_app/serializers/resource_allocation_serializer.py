# pulse_app/serializer/resource_allocation_serializer.py

from rest_framework import serializers
from datetime import date

from pulse_app.model.user import User
from pulse_app.model.designation_role import Designation
from pulse_app.model.project_assignment import ProjectAssignment
from pulse_app.constants.resource_allocation_codes import ResourceAllocationCodes


# ─────────────────────────────────────────────
# POST — Save Allocation
# ─────────────────────────────────────────────

class AllocatedDateSerializer(serializers.Serializer):
    start_date = serializers.DateField()
    end_date   = serializers.DateField()

    def validate_start_date(self, value):
        if value < date.today():
            raise serializers.ValidationError(
                "Start date must be today or a future date."
            )
        return value

    def validate(self, attrs):
        start = attrs.get('start_date')
        end   = attrs.get('end_date')

        if start and end and end <= start:
            raise serializers.ValidationError(
                "End date must be after start date."
            )
        return attrs


class AllocationUserSerializer(serializers.Serializer):
    id              = serializers.UUIDField()
    allocated_dates = AllocatedDateSerializer(many=True)
    amount          = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        required=False,
        allow_null=True,
    )

    def validate_id(self, value):
        request = self.context.get('request')
        org_id  = getattr(getattr(request, 'user', None), 'organization_id', None)

        if not User.objects.filter(
            id=value,
            organization_id=org_id,
            is_active=True,
            is_deleted=False,
        ).exists():
            raise serializers.ValidationError(
                "Employee not found or inactive."
            )
        return value

    def validate_allocated_dates(self, value):
        if not value:
            raise serializers.ValidationError(
                "At least one allocated_date entry is required."
            )
        return value


class AllocationItemSerializer(serializers.Serializer):
    designation_id = serializers.UUIDField()
    requirement_id = serializers.UUIDField(required=False, allow_null=True)
    users          = AllocationUserSerializer(many=True)

    def validate_designation_id(self, value):
        request = self.context.get('request')
        org_id  = getattr(getattr(request, 'user', None), 'organization_id', None)

        if not Designation.objects.filter(
            id=value,
            organisation_id=org_id,
            is_deleted=False,
        ).exists():
            raise serializers.ValidationError(
                "Designation not found."
            )
        return value

    def validate_users(self, value):
        if not value:
            raise serializers.ValidationError(
                "At least one user is required."
            )
        return value


class SaveAllocationSerializer(serializers.Serializer):
    allocations = AllocationItemSerializer(many=True)

    def validate_allocations(self, value):
        if not value:
            raise serializers.ValidationError(
                "allocations cannot be empty."
            )
        return value

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Pass request context down to all nested serializers
        request = self.context.get('request')
        if request:
            for allocation in self.fields['allocations'].child.fields.get('users', {}).child.fields.values():
                pass
            self.fields['allocations'].child.context['request'] = request
            self.fields['allocations'].child.fields['users'].child.context['request'] = request


# ─────────────────────────────────────────────
# PATCH — Extend Allocation
# ─────────────────────────────────────────────

class ExtensionItemSerializer(serializers.Serializer):
    assignment_id        = serializers.UUIDField()
    extension_start_date = serializers.DateField()
    extension_end_date   = serializers.DateField()

    def validate_assignment_id(self, value):
        if not ProjectAssignment.objects.filter(
            id=value,
            is_active=True,
            is_deleted=False,
        ).exists():
            raise serializers.ValidationError(
                "Assignment not found."
            )
        return value

    def validate(self, attrs):
        ext_start = attrs.get('extension_start_date')
        ext_end   = attrs.get('extension_end_date')

        if ext_start and ext_end and ext_end <= ext_start:
            raise serializers.ValidationError(
                "Extension end date must be after extension start date."
            )
        return attrs


class ExtendAllocationSerializer(serializers.Serializer):
    extensions = ExtensionItemSerializer(many=True)

    def validate_extensions(self, value):
        if not value:
            raise serializers.ValidationError(
                "extensions cannot be empty."
            )
        return value
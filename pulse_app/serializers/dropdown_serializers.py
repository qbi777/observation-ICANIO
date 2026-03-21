"""
pulse_app/serializers/dropdown_serializer.py

All dropdown serializers — validation and response shaping for dropdown endpoints.
No DB logic here.
"""
from rest_framework import serializers
from pulse_app.model.department import Department
from pulse_app.model.designation_role import Designation
from pulse_app.model.user import User
from pulse_app.model.industry import Industry


# ── Generic ───────────────────────────────────────────────────

class SimpleDropdownSerializer(serializers.Serializer):
    """Generic id + name pair — used for most dropdowns."""
    id   = serializers.UUIDField()
    name = serializers.CharField()


# ── Department + Designation (nested) ────────────────────────

class DesignationDropdownSerializer(serializers.ModelSerializer):
    class Meta:
        model  = Designation
        fields = ["id", "name"]


class DepartmentDesignationSerializer(serializers.ModelSerializer):
    """Department with its nested designations."""
    designation = serializers.SerializerMethodField()

    class Meta:
        model  = Department
        fields = ["id", "name", "designation"]

    def get_designation(self, obj):
        org_id       = self.context.get("org_id")
        designations = Designation.objects.filter(
            department=obj,
            organisation_id=org_id,
            is_deleted=False,
        )
        return DesignationDropdownSerializer(designations, many=True).data


# ── User name dropdowns ───────────────────────────────────────

class UserNameDropdownSerializer(serializers.ModelSerializer):
    """Any user dropdown that needs id + full name."""
    name = serializers.SerializerMethodField()

    class Meta:
        model  = User
        fields = ["id", "name"]

    def get_name(self, obj):
        return f"{obj.first_name} {obj.last_name}".strip()


# Aliases — semantic names used in controllers
ReportingToDropdownSerializer = UserNameDropdownSerializer
TechLeadDropdownSerializer    = UserNameDropdownSerializer
DevOpsDropdownSerializer      = UserNameDropdownSerializer


# ── Currency (symbol instead of name) ────────────────────────

class CurrencyDropdownSerializer(serializers.Serializer):
    id     = serializers.UUIDField()
    symbol = serializers.CharField()


# ── Industry ──────────────────────────────────────────────────    ← NEW
 
class IndustryDropdownSerializer(serializers.ModelSerializer):
    class Meta:
        model = Industry
        fields = ["id", "name"]